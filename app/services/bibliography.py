"""Edition-aware, household-scoped reading lists. No item or copy writes."""
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
from urllib.parse import urlsplit

from fastapi import HTTPException

from app import household
from app.services import book_identity, isbn, lists, published_series, series_names, series_number
from app.services.series_reference import title_key

CYCLES = {series_names.key(k): v for k, v in
          json.loads(Path(__file__).with_name("cycles.json").read_text("utf8")).items()}
STATES = {"unknown": "Inconnu", "ongoing": "En cours", "ended": "Terminée", "continued": "Reprise"}
GOALS = {"authors": "Originaux et coécritures", "all": "Tout collectionner", "limit": "Jusqu’au tome…"}
MODES = {"auto": "Automatique", "manual": "Manuelle", "fixed": "Bibliographie fixe"}
KINDS = {"original": "Original", "co": "Coécriture", "suite": "Continuation"}


def save(db, name, data):
    from app.routers.series import _fold_padded_meta
    _fold_padded_meta(db, name)
    db.execute(
        "INSERT INTO series_meta(name, household_id, bibliography) VALUES (?,?,?) "
        "ON CONFLICT(household_id,name) DO UPDATE SET bibliography=excluded.bibliography "
        "WHERE series_meta.household_id = excluded.household_id",
        (name, household.scope_id(db), json.dumps(data, ensure_ascii=False)))


def profiles(db):
    return {series_names.key(r["name"]): json.loads(r["bibliography"]) for r in db.execute(
        "SELECT name,bibliography FROM series_meta_live WHERE bibliography IS NOT NULL")}


def version(profile):
    return sha256(json.dumps(profile, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:20]


def profile(name, local, saved, cached=None):
    key = series_names.key(name)
    cycle = CYCLES.get(key)
    if cycle and not any(cycle["author"] in title_key(r["authors"] or "").split()
                         for r in local if not dict(r).get("provisional")):
        cycle = None
    p = dict(state=cycle["state"] if cycle else "unknown", goal="authors", limit=None,
             mode="fixed" if cycle and cycle["state"] == "ended" else "auto",
             suggestions=[], ignored=[], checked=None)
    p.update(saved.get(key, {}))
    if "books" not in p:
        if cycle:
            p["books"] = [dict({"source": "bibliography", "hardcover_book_id": None,
                                "author_key": cycle["author"], "reference_url": cycle["url"]}, **b)
                          for b in cycle["books"]]
            p["verified"] = "2026-12-16"
        else:
            p["books"] = published_series.for_series(name, local)
    p["managed"] = bool(p["books"] is not None or key in saved)
    if p["books"] is None and p["managed"]:
        p["books"] = cached or []
    if not p["managed"] and cached:
        # Bind edits to the exact snapshot displayed, including remote reordering.
        p["snapshot"] = version(cached)
    return p


def selected(p):
    if p["books"] is None:
        return None
    return [b for b in published_series.released(p["books"])
            if b.get("lang", "fr") == "fr"
            and not (p["goal"] == "authors" and b.get("kind") == "suite")
            and not (p["goal"] == "limit" and (b.get("series_position") is None
                                             or float(b["series_position"]) > p["limit"]))]


def holdings(db, books, local, unassigned):
    if not books or books[0].get("source") != "bibliography":
        return local
    # Linked editions can be shelved separately. Accept only visible, confirmed
    # ISBNs here. A generic title like Sur ordre cannot identify a specific part.
    codes = {b["isbn"] for b in books if b.get("isbn")}
    if not codes:
        return published_series.include_unassigned(books, local, unassigned)
    from app.config import BOOK_MEDIA_TYPES
    extra = published_series.include_unassigned([b for b in books if not b.get("isbn")], local, unassigned)
    known = {r["id"] for r in extra}
    params = tuple(BOOK_MEDIA_TYPES)
    rows = db.execute(
        f"SELECT i.id,i.title,i.authors,i.owned,i.isbn,i.isbn10,i.hardcover_book_id,i.publish_year,i.cover_path,"
        f"i.series_position,i.series_label,{lists.WISHLISTED_SQL} AS wishlisted "
        f"FROM items_live i WHERE i.media_type IN ({','.join('?' for _ in params)}) "
        f"AND i.isbn IN ({','.join('?' for _ in codes)}) AND NOT ({book_identity.PROVISIONAL_SQL})",
        (*params, *codes))
    return [*extra, *(r for r in rows if r["id"] not in known)]


def notices(p):
    today = date.today().isoformat()
    for b in p["books"] or []:
        if b.get("lang") == "vo":
            yield "VO", b["title"]
        elif (b.get("release_date") or "") > today:
            yield b["release_date"], b["title"]
    for b in p["suggestions"]:
        yield "À vérifier", b["title"]


def _validate_book(form, previous):
    def field(key, size=240):
        value = str(form.get(key, "")).strip()
        if len(value) > size:
            raise ValueError
        return value

    label = field("number", 32)
    pos, parsed_label = series_number.parse(label)
    title = field("title")
    source = field("url", 650)
    url = urlsplit(source)
    raw = field("isbn", 24)
    pair = isbn.canonical_isbn_pair(raw)
    when = field("release_date", 10)
    lang = field("lang")
    kind = field("kind")
    if (not title or pos is None or not 0 <= pos <= 9999 or (raw and not pair)
            or (source and (url.scheme != "https" or not url.hostname or url.username))
            or lang not in ("fr", "vo") or kind not in KINDS):
        raise ValueError
    b = dict(previous, title=title, series_position=pos, series_label=parsed_label,
             cycle=field("cycle"), original=field("original"), reference_url=source,
             release_date=date.fromisoformat(when).isoformat() if when else None,
             lang=lang, kind=kind, source="bibliography", hardcover_book_id=None,
             author_key=previous.get("author_key", ""), verified=date.today().isoformat())
    b.pop("comparison_isbn", None)
    b.pop("year", None)
    b.pop("on_sale_date", None)
    b["isbn"] = pair[0] if pair else None
    return b


def change(p, form, cached):
    if version(p) != form.get("version"):
        raise HTTPException(409, "La liste a changé. Recharge la page.")
    action = form.get("action")
    try:
        if action == "settings":
            state, goal, mode = (form.get(k) for k in ("state", "goal", "mode"))
            if state not in STATES or goal not in GOALS or mode not in MODES:
                raise ValueError
            limit = int(form.get("limit") or 0) if goal == "limit" else None
            if goal == "limit" and not 1 <= limit <= 9999:
                raise ValueError
            p.update(state=state, goal=goal, limit=limit, mode=mode)
        elif action in ("edit", "remove", "add", "accept", "ignore"):
            books = list(p["books"] if p["books"] is not None else (cached or []))
            idx = int(form.get("index", "-1"))
            previous = {}
            if action in ("edit", "remove"):
                if not 0 <= idx < len(books):
                    raise ValueError
                previous = books.pop(idx)
            if action in ("accept", "ignore"):
                if not 0 <= idx < len(p["suggestions"]):
                    raise ValueError
                suggestion = p["suggestions"].pop(idx)
                p["ignored"] = (p["ignored"] + [title_key(suggestion["title"])])[-300:]
            if action not in ("remove", "ignore"):
                b = _validate_book(form, previous)
                if len(books) >= 500 or any(
                    series_number.for_row(old) == series_number.for_row(b)
                    or (b["isbn"] and b["isbn"] == old.get("isbn")) for old in books
                ):
                    raise ValueError
                books.append(b)
            if action != "ignore":
                p["books"] = sorted(books, key=lambda x: series_number.sort_key(
                    x["series_position"], x.get("series_label")))
                p["verified"] = date.today().isoformat()
        else:
            raise ValueError
    except (ValueError, TypeError, IndexError):
        raise HTTPException(400, "Vérifie le numéro, la date, la source HTTPS et l’ISBN. Chaque rang doit être unique.")
    p.pop("managed", None)
    p.pop("snapshot", None)
    if p["books"] is None:
        p["books"] = cached or []
    # When a cached list is adopted, keep the same matching rules for every
    # row after a correction. Mixed sources would fall back to Hardcover.
    if any(b.get("source") == "bibliography" for b in p["books"]):
        for b in p["books"]:
            b.setdefault("author_key", "")
            b["source"] = "bibliography"
    return p
