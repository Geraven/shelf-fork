"""Owner controls for reviewing repeated titles and editions.

The comparison reuses the ordinary item merge and Trash semantics. Reviewed
pairs are persisted independently, so undoing a review does not modify either
record. Cover requests enqueue edition-aware lookups instead of blocking the
page on catalogue providers.
"""

from typing import Literal

from fastapi import APIRouter, Depends, Query, Request

from app import nav
from app.auth import require_role
from app.config import MEDIA_TYPES
from app.database import get_db
from app.i18n import N_, gettext
from app.services import cover_queue, duplicates, item_merge

page_router = APIRouter()
router = APIRouter(prefix="/api/duplicates")


@page_router.get("/duplicates")
async def duplicates_page(
    request: Request,
    field: Literal["", "title", "authors", "isbn"] = "",
    page: int = Query(1, ge=1),
    _=Depends(require_role("admin")),
):
    with get_db() as db:
        identifier, title_author, hidden = duplicates.groups(db)
        dismissed = duplicates.dismissed_pairs(db)
        editions, incomplete, page, pages = duplicates.catalogue_review(db, field, page)
    return request.app.state.templates.TemplateResponse(
        request, "duplicates.html", {
            "lists": (
                ("identifier", N_("Same ISBN or barcode"), None, identifier),
                ("title_author", N_("Same title and author"),
                 N_("Probably duplicates — check before merging."), title_author),
                ("editions", N_("Different ISBN editions"),
                 N_("These entries share a title and author, but have different ISBNs. Compare them with your physical copies."), editions),
            ),
            "hidden": hidden,
            "dismissed": dismissed,
            "incomplete": incomplete,
            "entry_query": nav.library_back({"from": "duplicates", "field": field, "page": page})["query"],
            "field": field,
            "page": page,
            "pages": pages,
            "media_types": MEDIA_TYPES,
            "fillable": sorted(item_merge.MERGE_FILLABLE),
            "edition_fields": sorted(item_merge.EDITION_FIELDS),
            "max_ids": duplicates.MAX_IDS,
        })


async def _ids(request: Request, *, exact: int | None = None) -> list[int] | str:
    try:
        body = await request.json()
    except ValueError:
        return "Invalid request"
    if not isinstance(body, dict):
        return "Invalid request"
    return duplicates.parse_ids(body.get("item_ids"), exact=exact)


@router.post("/dismiss")
async def dismiss(
    request: Request,
    _=Depends(require_role("admin")),
):
    ids = await _ids(request)
    if isinstance(ids, str):
        return {"ok": False, "message": ids}
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        refusal = duplicates.dismiss(db, ids)
        if refusal:
            db.rollback()
            return {"ok": False, "message": refusal}
    return {"ok": True, "pairs": len(ids) * (len(ids) - 1) // 2}


@router.delete("/dismiss")
async def restore(
    request: Request,
    _=Depends(require_role("admin")),
):
    ids = await _ids(request, exact=2)
    if isinstance(ids, str):
        return {"ok": False, "message": ids}
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        duplicates.restore(db, *ids)
    return {"ok": True}


@router.post("/keep")
async def keep(request: Request, _=Depends(require_role("admin"))):
    try:
        body = await request.json()
    except ValueError:
        body = None
    ids = duplicates.parse_ids(body.get("item_ids") if isinstance(body, dict) else None)
    if isinstance(ids, str):
        return {"ok": False, "message": gettext(ids)}
    keep_id = body.get("keep_id")
    if type(keep_id) is not int or keep_id not in ids:
        return {"ok": False, "message": gettext("Select the entry to keep.")}
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        refusal = duplicates.keep_only(db, ids, keep_id)
        if refusal:
            return {"ok": False, "message": gettext(refusal)}
    return {"ok": True}


@router.post("/covers")
async def covers(request: Request, _=Depends(require_role("admin"))):
    try:
        body = await request.json()
    except ValueError:
        body = None
    if not isinstance(body, dict):
        return {"ok": False, "message": gettext("Invalid request")}
    ids = None if "item_ids" not in body else duplicates.parse_ids(body["item_ids"])
    if isinstance(ids, str):
        return {"ok": False, "message": gettext(ids)}
    count = cover_queue.prioritize_missing(ids)
    if not count:
        return {"ok": False, "message": gettext("No missing covers eligible for search.")}
    return {"ok": True, "message": gettext("Missing covers queued. Refresh this page to see the results.")}
