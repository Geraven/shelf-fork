"""Bounded background enrichment of physical books, independent of page views."""
import asyncio
import logging
import time

import httpx

from app import household
from app.database import get_db, get_setting
from app.features import feature_enabled
from app.services import book_identity, collection_metadata as metadata, isbn, item_write, series_names

log = logging.getLogger(__name__)

_SELECT = (
    "SELECT i.id, i.title, i.authors, i.isbn, i.isbn10, i.series_name, i.series_position, i.series_label, "
    "i.publisher, i.publish_year, i.language, i.page_count, i.description, "
    f"{book_identity.PROVISIONAL_SQL} AS provisional FROM items_live i "
    "WHERE i.media_type IN ('book','comic','manga') "
)


def missing_synopses(db, item_id=None):
    query = _SELECT + "AND TRIM(COALESCE(i.description,'')) = '' "
    if item_id is not None:
        return db.execute(query + "AND i.id = ?", (item_id,)).fetchone()
    return db.execute(query + "ORDER BY i.id").fetchall()


def _identity(row):
    return tuple(row[k] for k in ("id", "isbn", "isbn10", "title", "authors", "series_name", "series_position", "series_label"))


def _series(db):
    return db.execute(
        "SELECT TRIM(i.series_name) name, group_concat(DISTINCT i.authors) authors "
        "FROM items_live i WHERE i.media_type IN ('book','comic','manga') "
        f"AND NOT ({book_identity.PROVISIONAL_SQL}) "
        "AND TRIM(i.series_name) <> '' AND NOT EXISTS (SELECT 1 FROM series_meta_live m "
        "WHERE TRIM(m.name) = TRIM(i.series_name) COLLATE NOCASE "
        "AND (TRIM(COALESCE(m.description,'')) <> '' OR m.source = 'manual')) "
        "GROUP BY TRIM(i.series_name) COLLATE NOCASE ORDER BY count(*) DESC"
    ).fetchall()


def candidates(db, include_series):
    # Interleave series with books so neither queue waits for the entire backlog.
    entries = {}
    if include_series:
        for row in _series(db):
            entries[("series", series_names.key(row["name"]), row["authors"])] = dict(row)
    books = db.execute(_SELECT + "AND (" + " OR ".join(
        f"trim(coalesce(i.{key}, '')) = ''" for key in metadata.FIELDS
    ) + ") ORDER BY i.id DESC")
    for row in books:
        if not row["provisional"] and isbn.stored_isbn_pair(row["isbn"], row["isbn10"]):
            entries[("book", *_identity(row))] = dict(row)
    return entries


def apply_book(db, snapshot, changes):
    # Hold a write lock only for the recheck and update. A manual correction,
    # deletion or ISBN change during the HTTP lookup always takes precedence.
    db.execute("BEGIN IMMEDIATE")
    current = db.execute(_SELECT + "AND i.id = ?", (snapshot["id"],)).fetchone()
    if not current or current["provisional"] or _identity(current) != _identity(snapshot):
        return False
    if current["language"] != snapshot["language"]:
        return False
    patch = {key: value for key, value in changes.items()
             if key in metadata.FIELDS and not str(current[key] or "").strip()}
    if not patch:
        return False
    item_write.update_item_fields(db, current["id"], patch)
    return True


def apply_series(db, snapshot, result):
    from app.routers.series import _upsert_series_description
    db.execute("BEGIN IMMEDIATE")
    if not any(dict(row) == snapshot for row in _series(db)):
        return False
    _upsert_series_description(db, snapshot["name"], *result)
    return True


async def process(job, google_key, client):
    if "id" in job:
        result = await metadata.edition(job, client, google_key)
        save = apply_book
    else:
        result = await metadata.series(job["name"], job["authors"], client)
        save = apply_series
    if result:
        with get_db() as db:
            return save(db, job, result)
    return False


async def run():
    from app.main import _household_ids

    due = {}
    await asyncio.sleep(45)
    async with httpx.AsyncClient(timeout=8) as client:
        while True:
            try:
                active = set()
                for hid in _household_ids():
                    with household.household_scope(hid):
                        with get_db() as db:
                            jobs = candidates(db, feature_enabled("series"))
                            key = get_setting(db, "google_books_api_key") or None
                        active.update((hid, k) for k in jobs)
                        # At most one series and four editions per household per pass.
                        quota = {"series": 1, "book": 4}
                        for k, job in jobs.items():
                            if not quota[k[0]] or due.get((hid, k), 0) > time.monotonic():
                                continue
                            quota[k[0]] -= 1
                            delay = 7 * 86400
                            try:
                                await asyncio.wait_for(process(job, key, client), timeout=40)
                            except Exception:
                                delay = 86400
                                log.exception("Metadata lookup failed for %s", k[0])
                            due[hid, k] = time.monotonic() + delay
                            await asyncio.sleep(5)
                due = {key: when for key, when in due.items() if key in active}
            except Exception:
                log.exception("Metadata sweep failed")
            await asyncio.sleep(60)
