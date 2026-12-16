"""Series completeness: match an online listing of a series to the library.

This module is pure — no database and no network. The caller reads the local
rows and fetches (or loads) a catalogue list; this module only compares them.
The check route (`/api/series/check`) and the series page both classify
through it, so they cannot disagree about which volume is owned, wishlisted or
missing. `parse_stored_books` is the one definition of a well-formed stored
list: the series page, the /series cards, Watch all and the item page read
through it (#273).
"""
from collections import Counter
import hashlib
import json
from urllib.parse import urlencode
import math
from dataclasses import asdict

from app.services.publication_dates import publication_label
from app.services import book_identity, buy_links, isbn, published_series, series_number, series_reference

_TYPOGRAPHIC = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})


def title_key(title: str) -> str:
    """A title as the completeness check compares it: case-folded, trimmed,
    and with typographic quotes folded to straight ones, so `Ender’s Game`
    from one provider meets `Ender's Game` from Hardcover."""
    return (title or "").translate(_TYPOGRAPHIC).casefold().strip()


def position(value) -> float | None:
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def classify(books, local) -> list[str]:
    """One status per reference book: `owned`, `wishlist` or `missing`.

    `books` is Hardcover's list (each with `hardcover_book_id`, `title` and
    `series_position`). `local` is any sequence of mappings with `id`,
    `title`, `owned`, `wishlisted`, `hardcover_book_id` and `series_position`.
    Neither is modified. Callers pass book rows only: Hardcover lists books,
    so a game row is never a correct match (#271).
    """
    return [_status(row) for row in _matches(books, local)]


def _status(row):
    if row and row["owned"]:
        return "owned"
    return "wishlist" if row and row["wishlisted"] else "missing"


def _matches(books, local):
    source = reference_source(books)
    if source == "bibliography":
        return _bibliography_matches(books, local)
    if source != "hardcover":
        # The provider matched the edition using titles and positions.
        # A labelled part such as 2a cannot stand in for the whole tome 2.
        ranked = {"owned": 2, "wishlist": 1, "missing": 0}
        # A publisher can count parts as separate volumes while the owner
        # shelves them as 3, 3a, 4. Reserve confirmed ISBNs across the entire
        # list first, so an earlier position cannot claim a later edition.
        codes = [isbn.canonical_isbn_pair(book.get("isbn")) for book in books]
        unique = {code for code, count in Counter(codes).items() if code and count == 1}
        editions = {}
        fallback = []
        for row in sorted(local, key=lambda r: ranked[_status(r)]):
            fields = dict(row)
            code = isbn.stored_isbn_pair(fields.get("isbn"), fields.get("isbn10"))
            if code in unique and not fields.get("provisional"):
                editions[code] = row
            else:
                fallback.append(row)
        by_position = {}
        for row in fallback:
            key = position(row["series_position"])
            if key is not None and series_number.for_row(row).isdecimal():
                previous = by_position.get(key)
                if previous is None or ranked[_status(row)] > ranked[_status(previous)]:
                    by_position[key] = row
        # A catalogue match may have been confirmed by an unnumbered record.
        # Adopt it only when its title identifies exactly one reference volume.
        titles = [series_reference.title_key(book["title"]) for book in books]
        counts = Counter(titles)
        unnumbered = {}
        for row in fallback:
            if row["series_position"] is None:
                unnumbered[series_reference.title_key(row["title"])] = row
        matches = []
        used = set()
        for book, title, code in zip(books, titles, codes):
            numbered = by_position.get(position(book["series_position"]))
            exact = unnumbered.get(title) if title and counts[title] == 1 else None
            available = [r for r in (editions.get(code), numbered, exact) if r and r["id"] not in used]
            best = max(available, key=lambda row: ranked[_status(row)], default=None)
            if best:
                used.add(best["id"])
            matches.append(best)
        return matches
    by_hc_id = {r["hardcover_book_id"]: r for r in local if r["hardcover_book_id"]}
    by_title = {}
    for row in sorted(local, key=lambda r: (r["owned"], r["wishlisted"])):
        by_title[title_key(row["title"])] = row
    # Position fallback: a volume catalogued from another provider (ISBN scan,
    # CSV import, a different-language edition) has no hardcover_book_id and a
    # title that may differ from Hardcover's, so neither key above finds it and
    # an owned volume reads as missing (#166). The position it was shelved at
    # is still a series fact.
    by_pos: dict[float, list] = {}
    for r in local:
        pos = position(r["series_position"])
        if pos is not None:
            by_pos.setdefault(pos, []).append(r)

    # Pass 1: id and title matches. They run over every book before any
    # position fallback, so a row a later book matches by id or title is
    # already claimed when the fallback looks for a candidate — one local
    # book cannot fill two positions, whatever order Hardcover lists them in.
    titles = [title_key(b["title"]) for b in books]
    counts = Counter(titles)
    claimed = set()
    matches = [None] * len(books)
    for i, book in enumerate(books):
        row = by_hc_id.get(book["hardcover_book_id"])
        if row and row["id"] not in claimed:
            matches[i] = row
            claimed.add(row["id"])
    for i, title in enumerate(titles):
        row = by_title.get(title)
        if title and counts[title] == 1 and not matches[i] and row and row["id"] not in claimed:
            matches[i] = row
            claimed.add(row["id"])

    # Pass 2: the position fallback. An owned row wins a shared position over
    # an unowned one, and that rule holds for a position an id/title match
    # filled with a row you do not own, wishlisted or not: an owned omnibus
    # shelved at #1 still answers "owned" for book 1 beside a single edition
    # you only wishlisted.
    for i, b in enumerate(books):
        if matches[i] is not None and matches[i]["owned"]:
            continue
        pos = position(b["series_position"])
        free = [r for r in by_pos.get(pos, ()) if r["id"] not in claimed] if pos is not None else []
        candidate = next((r for r in free if r["owned"]), None)
        if candidate is None and matches[i] is None:
            candidate = free[0] if free else None
        if candidate is not None:
            matches[i] = candidate
            claimed.add(candidate["id"])

    return matches


def _bibliography_matches(books, local):
    # Match titles before positions. Multiple French parts can have the same
    # position, and imported records can have no position at all.
    candidates = sorted(local, key=lambda row: {"owned": 0, "wishlist": 1, "missing": 2}[_status(row)])
    keys = [published_series.volume_titles(book) for book in books]
    by_code = {b.get("comparison_isbn") or b.get("isbn"): i for i, b in enumerate(books)}
    by_title = {title: i for i, titles in enumerate(keys) for title in titles}
    parts = {book_identity.part_key(b["series_label"]): i for i, b in enumerate(books) if b.get("series_label")}
    matches = [None] * len(books)
    claimed = set()
    for row in candidates:
        fields = dict(row)
        pair = None if fields.get("provisional") else isbn.stored_isbn_pair(fields.get("isbn"), fields.get("isbn10"))
        code = by_code.get(pair[0]) if pair else None
        title = by_title.get(published_series.volume_title(row["title"]))
        label = series_number.for_row(row).casefold()
        part = parts.get(book_identity.part_key(label))
        evidence = {i for i in (code, title, part) if i is not None}
        if not evidence:
            continue
        # A conflicting title, ISBN or part must stay unresolved. Reserve
        # the row even then so the weaker position fallback cannot reuse it.
        claimed.add(row["id"])
        if len(evidence) == 1:
            index = evidence.pop()
            if matches[index] is None:
                matches[index] = row
    for index, book in enumerate(books):
        if matches[index] and matches[index]["owned"]:
            continue
        if book.get("series_label"):
            continue
        for row in candidates:
            if row["id"] in claimed or dict(row).get("series_label"):
                continue
            if position(row["series_position"]) != position(book["series_position"]):
                continue
            # Number-only placeholders are common in CSV imports. For a
            # named work, trust its title over its potentially imported number.
            words = published_series.volume_title(row["title"]).split()
            if len(words) < 2 or words[-2] != "tome" or not words[-1].isdigit():
                continue
            if matches[index] is None or row["owned"]:
                matches[index] = row
                claimed.add(row["id"])
                break
    return matches


def local_volumes(local, excluded_numbers=(), excluded_ids=()):
    """Visible volumes that have no matching reference entry, one per local slot."""
    volumes = {}
    for item in local:
        number = series_number.for_row(item)
        if item["id"] in excluded_ids or (number and number in excluded_numbers):
            continue
        key = (number, "") if number else ("", title_key(item["title"]))
        previous = volumes.get(key)
        if previous is None or item["owned"]:
            volumes[key] = {
                "title": item["title"], "series_position": item["series_position"], "number": number,
                "local_item_id": item["id"], "local_cover_path": dict(item).get("cover_path"),
                "status": _status(item),
                **({"publication_label": publication_label({}, item)} if not item["owned"] else {}),
            }
    return list(volumes.values())


def build_result(name, books, local, cfg) -> dict:
    """The `/api/series/check` response for `books` against `local`.

    Every row is a new dict (`{**b, ...}`), so `books` is left exactly as the
    caller passed it — the check route stores that raw list after calling this.
    `cfg` is the buy-links configuration, or None when buy links are off.
    """
    out = []
    for b, match in zip(books, _matches(books, local)):
        status = _status(match)
        cover_url = b.get("cover_url")
        if not isinstance(cover_url, str) or not cover_url.startswith("https://"):
            cover_url = None
        row = {
            **b, "status": status, "series_name": name, "display_cover_url": cover_url,
            "number": series_number.display(position(b["series_position"]), b.get("series_label")) or "",
        }
        if match:
            row["local_item_id"] = match["id"]
            row["local_cover_path"] = dict(match).get("cover_path")
        if status != "owned":
            row["publication_label"] = publication_label(b, match, name)
        if status != "owned" and not row.get("local_cover_path") and not cover_url:
            key = hashlib.sha256(json.dumps([name, row["number"], b["title"], b.get("isbn"),
                                             b.get("comparison_isbn")]).encode()).hexdigest()[:24]
            row["art_key"] = key
            row["art_path"] = "/api/series/volume-cover?" + urlencode({"name": name, "key": key})
        if status == "missing":
            row["buy_links"] = [
                asdict(l) for l in buy_links.for_book(
                    cfg, title=b["title"], authors=b.get("authors") or "", isbn13=b.get("isbn"))
            ] if cfg else []
        out.append(row)

    missing = sum(1 for b in out if b["status"] == "missing")
    wishlisted = sum(1 for b in out if b["status"] == "wishlist")

    # The CSP build refuses arrow functions, so the template cannot ask
    # "does any row carry a Bookshop link"; the server answers it here.
    links = [l for b in out for l in b.get("buy_links", ())]
    disclosure = {"bookshop": any(l["store"] == "bookshop" for l in links)} if links else None

    source = reference_source(books)
    excluded_ids = {book.get("local_item_id") for book in out}
    if source == "bibliography":
        known_titles = {title for book in books for title in published_series.volume_titles(book)}
        excluded_ids.update(row["id"] for row in local if published_series.volume_title(row["title"]) in known_titles)
    additional = [
        volume for volume in local_volumes(local, {book["number"] for book in out}, excluded_ids)
        if volume["status"] != "missing"
    ]
    result = {"ok": True, "series": name, "total": len(out), "missing": missing,
              "wishlisted": wishlisted,
              "books": out, "buy_links_disclosure": disclosure}
    if additional:
        result["local_volumes"] = additional
    if source != "hardcover":
        result["source"] = source
    return result


def reference_source(books) -> str:
    source = books[0].get("source") if books else None
    return source if source in ("bnf", "gcd", "urban", "bibliography") and all(b.get("source") == source for b in books) else "hardcover"


def parse_stored_books(raw) -> list | None:
    """The stored Hardcover list, or None when it is not the shape a check
    writes (a hand-edited database or an older build): the page then reads as
    never checked, and the next check overwrites the value instead of a 500."""
    try:
        books = json.loads(raw)
    except (json.JSONDecodeError, UnicodeDecodeError, TypeError):
        return None
    if not isinstance(books, list):
        return None
    for b in books:
        if not isinstance(b, dict) or "hardcover_book_id" not in b:
            return None
        try:
            hash(b["hardcover_book_id"])
        except TypeError:
            return None
        if not isinstance(b.get("title"), str) or "series_position" not in b:
            return None
        # build_result reads `b.get("authors") or ""`, and Hardcover sends
        # None for a book with no credited author, so None is a valid value.
        if b.get("authors") is not None and not isinstance(b["authors"], str):
            return None
        # classify reads `float(series_position)`; an oversized int raises
        # OverflowError and a NaN/inf would sort wrongly, so only None or a
        # finite, float-safe number passes.
        if b["series_position"] is not None:
            try:
                if not math.isfinite(float(b["series_position"])):
                    return None
            except (TypeError, ValueError, OverflowError):
                return None
        # The check never stores `buy_links` (build_result adds them at read
        # time), so a stored key is foreign. The card iterates it as a list of
        # {store, ...} dicts; anything else is rejected, not stripped, like
        # every other wrong shape here.
        if "buy_links" in b and not (
                isinstance(b["buy_links"], list)
                and all(isinstance(l, dict) and isinstance(l.get("store"), str)
                        for l in b["buy_links"])):
            return None
    return books
