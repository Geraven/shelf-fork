"""Read-only series previews. A scan is evidence for a reference, never a holding."""
import asyncio

import httpx

from app.config import BOOK_MEDIA_TYPES
from app.database import get_db
from app.services import (
    bibliography as bib, book_identity, cover_cache, isbn, published_series,
    series_completeness as sc, series_list, series_names, series_number, series_reference,
)
from app.services.publication_dates import publication_label


def tile(row, *, saved=True):
    path = row.get("local_cover_path")
    pair = isbn.stored_isbn_pair(row.get("isbn"), row.get("comparison_isbn"))
    cover = None
    if path and path.startswith("covers/"):
        cover = "/" + cover_cache.browser_path(path, 120)
    elif pair:
        cover = "/api/store/cover/" + pair[0]
    elif saved:
        cover = row.get("art_path")
    return dict(number=row["number"], title=row["title"], status=row["status"],
                cover=cover, date=row.get("publication_label"))


def _scan(metadata, code):
    identity = book_identity.volume_identity(metadata, code)
    name = (metadata.get("series_name") or metadata.get("volume_heading") or "").strip()
    if not name and identity.series:
        name = published_series.reference_name(identity.series)
        if not name:
            name = book_identity.heading_name(metadata.get("title") or "")
    if not name or len(name) > 250:
        return None
    try:
        pos, label = series_number.parse(identity.number)
    except ValueError:
        pos, label = None, None
    return dict(title=metadata.get("title") or name, authors=metadata.get("authors") or "",
                series_name=name, series_position=pos, series_label=label, isbn=code,
                language=metadata.get("language") or "fr", media_type=metadata.get("media_type") or "book",
                year=metadata.get("publish_year"))


def _slot(rows, scan):
    # A title alone cannot choose between identically named parts.
    exact = [r for r in rows if scan["isbn"] in (r.get("isbn"), r.get("comparison_isbn"))]
    if exact:
        return exact[0] if len(exact) == 1 else None
    number = series_number.for_row(scan)
    if number:
        candidates = [r for r in rows if r["number"].casefold() == number.casefold()]
    else:
        title = published_series.volume_title(scan["title"])
        candidates = [r for r in rows if title in published_series.volume_titles(r)]
    return candidates[0] if len(candidates) == 1 else None


def _render(scan, books, local, saved):
    name = scan["series_name"]
    result = sc.build_result(name, books, local, None)
    rows = result["books"] + result.get("local_volumes", [])
    slot = _slot(rows, scan)
    # A different edition at an occupied position gets its own tile.
    if slot is not None and slot["status"] == "owned":
        scan = {**scan, "series_position": slot["series_position"], "series_label": slot.get("series_label")}
        slot = None
    if slot is None:
        slot = dict(scan, number=series_number.for_row(scan), status="missing",
                    publication_label=publication_label(scan))
        rows.append(slot)
    elif scan["isbn"] not in (slot.get("isbn"), slot.get("comparison_isbn")):
        slot.update(isbn=scan["isbn"], title=scan["title"], local_cover_path=None,
                    publication_label=publication_label(scan))
    # With no catalogue only infer gaps in a short, plain integer sequence.
    if not books and all(r["number"].isascii() and r["number"].isdigit() for r in rows):
        numbers = {int(r["number"]) for r in rows}
        if max(numbers) <= 50:
            rows.extend(dict(title=f"Tome {n}", number=str(n), series_position=n, status="missing")
                        for n in range(1, max(numbers)) if n not in numbers)
    rows.sort(key=lambda r: series_number.sort_key(sc.position(r["series_position"]), r["number"]))
    return dict(name=name, partial=not books or slot not in result["books"],
                focus=next(i for i, r in enumerate(rows) if r is slot),
                volumes=[tile(row, saved=saved) for row in rows])


async def preview(metadata, code):
    scan = _scan(metadata, code)
    if not scan:
        return None
    name = scan["series_name"]
    with get_db() as db:
        entries = series_list.series_list(db, name=name)
        local = [r for s in entries for r in s["items"] if r["media_type"] in BOOK_MEDIA_TYPES]
        if local:
            name = scan["series_name"] = entries[0]["name"]
        row = db.execute("SELECT hc_books FROM series_meta_live WHERE " +
                         series_names.MATCH_SQL.format(col="name"), (series_names.key(name),)).fetchone()
        cached = sc.parse_stored_books(row[0]) if row and row[0] else None
        profile = bib.profile(name, local or [scan], bib.profiles(db), cached)
        books = bib.selected(profile) if profile["managed"] else published_series.released(cached)
        if books:
            local = bib.holdings(db, books, local, published_series.unassigned_volumes(db))
    saved = bool(books and entries)
    if not books and not profile["managed"]:
        # Release SQLite before waiting on a remote catalogue. An outage must
        # not hide the scanned volume or the library's existing volumes.
        try:
            books = await asyncio.wait_for(
                series_reference.get_series_books(name, [scan], include_comics=True), timeout=7)
        except (TimeoutError, httpx.HTTPError):
            books = None
    return _render(scan, books or [], local, saved)
