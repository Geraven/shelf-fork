"""Edition-aware cover recovery for unattended retries."""
import os
from pathlib import Path
import tempfile

from app.database import get_db, get_setting
from app.services import authors, covers, googlebooks, isbn, national, openlibrary, series_number, series_reference

_CATALOGUE_FIELDS = """
    SELECT i.title, i.authors, i.isbn, i.language, i.media_type, i.series_name,
           i.series_position, i.series_label, i.cover_path, i.cover_review_dismissed,
           EXISTS (SELECT 1 FROM item_tags it JOIN tags_live t ON t.id = it.tag_id
                   WHERE it.item_id = i.id AND LOWER(t.name) IN ('bd','comic','comics','manga','mangas')) AS comic_tag
    FROM items_live i WHERE i.id = ?
"""


async def gcd_cover(row, cache):
    name, lang = row["series_name"], row["language"]
    if not name or lang not in ("fr", "en") or not series_number.for_row(row).isdecimal():
        return None
    if row["media_type"] not in ("comic", "manga") and not row["comic_tag"]:
        return None
    wanted = isbn.canonical_isbn_pair(row["isbn"])
    title = series_reference.title_key(row["title"])
    for series in dict.fromkeys((name, name.partition(" — ")[0])):
        key = (series, lang)
        if key not in cache:
            cache[key] = await series_reference._within_budget(series_reference._gcd_rows(series, lang))
        rows = cache[key]
        if rows is None:
            return None
        # Reject a choice between different printings even when their titles agree.
        matches = [
            book for _, number, book in rows
            if number == row["series_position"]
            and title and series_reference.title_key(book["title"]) == title
            and (not row["isbn"] or wanted and isbn.canonical_isbn_pair(book.get("isbn")) == wanted)
        ]
        if matches:
            url = matches[0].get("cover_url")
            return url if len(matches) == 1 and isinstance(url, str) and covers.is_allowed_cover_url(url) else None
    return None


async def _openlibrary_cover(row, client):
    if row["series_name"] or not row["authors"]:
        return None
    language = row["language"]
    result = await openlibrary.search_by_title_author(
        row["title"], row["authors"].split(",")[0].strip(), client, lang=language or "en",
    )
    title = series_reference.title_key(row["title"])
    candidates = {
        hit["cover_url"] for hit in result
        if hit.get("cover_url") and title == series_reference.title_key(hit["title"])
        and authors.matches(row["authors"], hit.get("authors"))
        and (not language or language in {national.to_iso639_1(code) for code in hit["languages"]})
    }
    return next(iter(candidates)) if len(candidates) == 1 else None


async def recover(item_id, client, cache):
    """Apply a confirmed cover only if the item is unchanged after the lookup."""
    with get_db() as db:
        row = db.execute(_CATALOGUE_FIELDS, (item_id,)).fetchone()
        google_key = get_setting(db, "google_books_api_key")
    if not row or row["cover_path"] or row["cover_review_dismissed"]:
        return None

    directory = covers.COVERS_DIR
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".cover-search-", dir=directory) as tmp:
        stage = Path(tmp)
        code = isbn.canonical_isbn_pair(row["isbn"])
        path = await covers.download_cover(item_id, code[0], None, None, client, destination=stage) if code else None
        if not path:
            url = await gcd_cover(row, cache)
            if not url and not row["isbn"]:
                url = await _openlibrary_cover(row, client)
            if url:
                path = await covers.download_cover(item_id, None, url, None, client, destination=stage)
        if not path and code:
            google = await googlebooks.lookup(code[0], client, api_key=google_key, exact_isbn=True)
            if google.found and (url := google.payload.get("cover_url")):
                path = await covers.download_cover(item_id, None, url, None, client, destination=stage)
        if not path:
            return None

        name = f"{item_id}.jpg"
        with get_db() as db:
            db.execute("BEGIN IMMEDIATE")
            current = db.execute(_CATALOGUE_FIELDS, (item_id,)).fetchone()
            if current is None or dict(current) != dict(row):
                return None
            os.replace(stage / name, directory / name)
            covers.set_item_cover(db, item_id, path, touch=True)
        return path
