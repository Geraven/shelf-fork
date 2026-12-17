"""Personal queues for deferred ISBN scans and explicit duplicate actions."""

import json
import logging
import sqlite3
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal
from uuid import UUID

import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.auth import require_role
from app.config import BOOK_MEDIA_TYPES, HTTP_TIMEOUT, canonical_media_type
from app.database import get_db, get_setting
from app.routers import items_common, scan_copy
from app.row_ids import RowId
from app.services import (
    bnf, book_identity, cover_queue, covers, detect, googlebooks, isbn, item_write,
    national, openlibrary, scan_outcome, sudoc,
)
from app.services.restore_report import restored_status

router = APIRouter(prefix="/api/isbn-scans", dependencies=[Depends(require_role("editor"))])
logger = logging.getLogger(__name__)
Action = Literal["review", "copy", "refresh"]
_SCOPE = "(household_id, user_id) = (SELECT household_id, user_id FROM temp._scope)"


class Preference(BaseModel):
    action: Action


class Capture(Preference):
    capture_key: UUID
    isbn: str = Field(max_length=64)
    media_type: str = Field(default="auto", max_length=32)
    location_id: RowId | None = None


class ProcessScan(BaseModel):
    action: Action | None = None


def _scan(db, scan_id):
    row = db.execute(f"SELECT * FROM pending_isbn_scans WHERE id = ? AND {_SCOPE}", (scan_id,)).fetchone()
    if row is None:
        raise HTTPException(404, "Scan not found")
    return row


def _item(db, code, media_type):
    """Return a live edition, None for a new ISBN, or False for an ambiguous match."""
    pair = isbn.canonical_isbn_pair(code)
    candidates = db.execute(
        f"SELECT i.*, {book_identity.PROVISIONAL_SQL} AS provisional FROM items_live i "
        "WHERE isbn = ? OR isbn = ? OR isbn10 = ?", (pair[0], pair[1], pair[1]),
    ).fetchall()
    books = [row for row in candidates if row["media_type"] in BOOK_MEDIA_TYPES]
    exact_type = [row for row in books if row["media_type"] == media_type]
    if len(exact_type) == 1:
        return exact_type[0]
    if len(books) > 1:
        return False
    return books[0] if books else None


@router.get("")
def list_scans():
    with get_db() as db:
        pref = db.execute(f"SELECT action FROM isbn_scan_preferences WHERE {_SCOPE}").fetchone()
        scans = db.execute(
            f"SELECT id, isbn, action, result FROM pending_isbn_scans WHERE {_SCOPE} AND NOT finished ORDER BY id"
        ).fetchall()
    return {
        "action": pref["action"] if pref else "review",
        "scans": [{**dict(row), "result": json.loads(row["result"] or "null")} for row in scans],
    }


@router.put("/preference")
def set_preference(payload: Preference):
    with get_db() as db:
        db.execute(
            "INSERT INTO isbn_scan_preferences (household_id, user_id, action) "
            "SELECT household_id, user_id, ? FROM temp._scope WHERE user_id IS NOT NULL "
            "ON CONFLICT (household_id, user_id) DO UPDATE SET action = excluded.action",
            (payload.action,),
        )
    return {"action": payload.action}


@router.post("")
def capture_scan(payload: Capture):
    pair = isbn.canonical_isbn_pair(payload.isbn)
    if pair is None:
        raise HTTPException(422, "Invalid ISBN")
    hint = canonical_media_type(payload.media_type)
    media_type = "auto" if hint == "auto" else detect.isbn_media_type(hint)
    key = str(payload.capture_key)
    with get_db() as db:
        # Serialize the queue lookup and insertion, including across tabs.
        db.execute("BEGIN IMMEDIATE")
        previous = db.execute(
            f"SELECT id, isbn, action FROM pending_isbn_scans WHERE capture_key = ? AND {_SCOPE}", (key,),
        ).fetchone()
        if previous is not None:
            return dict(previous)
        pending = db.execute(
            f"SELECT id, isbn, action, result FROM pending_isbn_scans WHERE isbn = ? AND {_SCOPE} "
            "AND NOT finished ORDER BY id LIMIT 1", (pair[0],),
        ).fetchone()
        if pending is not None:
            return {**dict(pending), "result": json.loads(pending["result"] or "null"), "duplicate": True}
        try:
            item_write.validated_location_id(db, payload.location_id)
        except ValueError as exc:
            raise HTTPException(422, "Invalid location") from exc
        db.execute(
            "INSERT INTO pending_isbn_scans (household_id, user_id, capture_key, isbn, action, media_type, location_id) "
            "SELECT household_id, user_id, ?, ?, ?, ?, ? FROM temp._scope WHERE user_id IS NOT NULL",
            (key, pair[0], payload.action, media_type, payload.location_id),
        )
        row = db.execute(
            f"SELECT id, isbn, action FROM pending_isbn_scans WHERE capture_key = ? AND {_SCOPE}", (key,),
        ).fetchone()
    return dict(row)


@router.delete("/{scan_id}")
def discard_scan(scan_id: RowId):
    with get_db() as db:
        _scan(db, scan_id)
        db.execute(
            f"UPDATE pending_isbn_scans SET finished = 1, result = ? WHERE id = ? AND {_SCOPE} AND NOT finished",
            (json.dumps({"status": "discarded"}), scan_id),
        )
    return {"ok": True}


async def _refresh_fields(code, item, client, api_key, directory):
    # Open Library resolves an edition by its ISBN. Google search can return
    # a nearby edition, so its refresh results must confirm the identifier.
    metadata = (await openlibrary.lookup(code, client)).payload or {}
    google = {}
    if not all(metadata.get(field) for field in ("description", "cover_id", "title", "authors")):
        google = (await googlebooks.lookup(code, client, api_key=api_key, exact_isbn=True)).payload or {}
    description = metadata.get("description") or google.get("description")
    description = (description.strip() or None) if isinstance(description, str) else None
    cover_path = await covers.download_cover(
        item["id"], code, google.get("cover_url"), metadata.get("cover_id"), client,
        destination=directory,
    )
    details = {**google, **{key: value for key, value in metadata.items() if value}}
    if national.provider_for(code) is bnf:
        missing_volume = item["series_position"] is None and item["source"] in {"bnf", "sudoc"}
        bnf_details = ((await bnf.lookup(code, client)).payload or {}) if missing_volume else {}
        if (missing_volume and bnf_details.get("series_position") is None) or any(
            not (item[field] or details.get(field) or bnf_details.get(field))
            for field in ("authors", "publisher", "publish_year", "page_count")
        ):
            sudoc_details = (await sudoc.lookup(code, client)).payload or {}
        else:
            sudoc_details = {}
        details = {**{key: value for key, value in details.items() if value}, **sudoc_details, **bnf_details}
    return description, cover_path, details


def _apply(db, row, action, item, metadata, source, hc_ids, refresh, directory):
    if item and item["provisional"]:
        return {"status": "csv_conflict"}, None
    if item is False:
        return {"status": "ambiguous"}, None
    if item is None:
        if not metadata:
            return {"status": "not_found"}, None
        media_type = detect.isbn_media_type(row["media_type"], metadata.get("media_type_hint"))
        if action == "refresh":
            candidate = book_identity.refresh_candidate(db, media_type, metadata, row["isbn"])
            if candidate is False:
                return {"status": "ambiguous_title"}, None
            if candidate is not None:
                fields = book_identity.missing_details(candidate, metadata)
                fields["isbn"] = row["isbn"]
                item_id = candidate["id"]
                item_write.update_item_fields(db, item_id, fields)
                return {"status": "linked", "item_id": item_id}, (
                    item_id if not candidate["cover_path"] else None
                )
        item_id = items_common._save_item(
            metadata, row["isbn"], media_type, row["location_id"], source, hc_ids, connection=db,
        )
        return {"status": restored_status(item_id, "added"), "item_id": item_id}, item_id

    item_id = item["id"]
    result = {"status": "duplicate", "item_id": item_id}
    if action != "refresh" and not item["owned"]:
        if item_write.promote_wishlisted(db, item_id):
            result["status"] = "promoted"
        elif action == "copy":
            return {"status": "not_owned", "item_id": item_id}, None
    elif action == "copy":
        from app.config import collection_mode
        if collection_mode():
            return result, None
        scan_copy.add_scanned_copy(db, item, row["location_id"])
        result["status"] = "copy_added"

    if action == "refresh":
        if refresh is None or refresh[0] != item_id:
            return {"status": "retry"}, None
        _, description, cover_path, metadata = refresh
        fields = book_identity.missing_details(item, metadata)
        if description:
            fields["description"] = description
        if fields:
            item_write.update_item_fields(db, item_id, fields)
        if cover_path:
            (directory / f"{item_id}.jpg").replace(covers.COVERS_DIR / f"{item_id}.jpg")
            covers.set_item_cover(db, item_id, cover_path, touch=True)
        result = {
            "status": "updated" if fields or cover_path else "no_update",
            "item_id": item_id, "description": bool(description), "cover": bool(cover_path),
            "details": any(field != "description" for field in fields),
        }
    return result, None


@router.post("/{scan_id}/process")
async def process_scan(scan_id: RowId, payload: ProcessScan):
    """Fetch before taking a write lock, then apply once with the queue receipt."""
    with get_db() as db:
        row = _scan(db, scan_id)
        if row["finished"]:
            return json.loads(row["result"])
        item = _item(db, row["isbn"], row["media_type"])
        settings = (get_setting(db, "hardcover_token"), get_setting(db, "google_books_api_key"))
    action = payload.action or row["action"]
    metadata = refresh = None
    lookup_status = None
    source, hc_ids = "manual", {}
    covers.COVERS_DIR.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".isbn-", dir=covers.COVERS_DIR) as temporary:
        directory = Path(temporary)
        if item is None or (item and not item["provisional"] and action == "refresh"):
            async with httpx.AsyncClient(timeout=HTTP_TIMEOUT) as client:
                if item is None:
                    metadata, source, hc_ids, cascade = await items_common._lookup_metadata(
                        row["isbn"], settings[0], client, google_api_key=settings[1],
                        exact_isbn=action == "refresh",
                    )
                    lookup_status = scan_outcome.not_found_status(cascade)
                else:
                    description, cover_path, details = await _refresh_fields(
                        row["isbn"], item, client, settings[1], directory,
                    )
                    refresh = (item["id"], description, cover_path, details)

        new_item = None
        try:
            with get_db() as db:
                db.execute("BEGIN IMMEDIATE")
                row = _scan(db, scan_id)
                if row["finished"]:
                    return json.loads(row["result"])
                current = _item(db, row["isbn"], row["media_type"])
                result, new_item = _apply(db, row, action, current, metadata, source, hc_ids, refresh, directory)
                if result["status"] == "not_found":
                    if lookup_status == "quota":
                        result = {"status": "quota"}
                    elif lookup_status in {"offline", "unavailable"}:
                        result = {"status": "retry"}
                finished = result["status"] not in {
                    "not_found", "quota", "ambiguous", "ambiguous_title", "csv_conflict", "not_owned", "retry", "no_update", "duplicate",
                }
                db.execute(
                    f"UPDATE pending_isbn_scans SET action = ?, result = ?, finished = ? WHERE id = ? AND {_SCOPE}",
                    (action, json.dumps(result), finished, scan_id),
                )
        except (OSError, ValueError, sqlite3.IntegrityError):
            logger.exception("Could not process ISBN scan %s", scan_id)
            with get_db() as db:
                db.execute(
                    f"UPDATE pending_isbn_scans SET action = ?, result = ? "
                    f"WHERE id = ? AND {_SCOPE} AND NOT finished",
                    (action, json.dumps({"status": "retry"}), scan_id),
                )
                return json.loads(_scan(db, scan_id)["result"])

    if new_item and result["status"] in {"added", "linked"}:
        cover_queue.enqueue(new_item, {
            "cover_id": metadata.get("cover_id"),
            "cover_url": metadata.get("cover_url") if source != "hardcover" else None,
            "hardcover_cover_url": metadata.get("cover_url") if source == "hardcover" else hc_ids.get("cover_url"),
        })
    return result
