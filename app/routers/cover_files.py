"""`/covers/{name}` — a cover file, served only to the household that owns it.

Households 1a, design §5 (decisions 11 and 12). This replaces the
`app.mount("/covers", ...)` StaticFiles mount, which served any file in the
covers directory to any signed-in session, whatever library it belonged to.
Unversioned URLs still work. Versioned URLs are scoped to a user and household.

- `<id>.jpg` is served when the item is this household's and its stored
  `cover_path` names exactly this file. The lookup reads the physical items
  table with the household predicate, not `items_live`: the Trash page shows
  a trashed item's cover, and the view hides that row. It still fails closed,
  because an unscoped connection matches nothing. It takes the item
  visibility predicate (`household.visible_sql`, row 14d), so a viewer who
  knows a private item's file name gets the same 404 as for another
  library's cover.
- `preview_<isbn13>.jpg` is a scan preview, not yet any item's. It is served
  to any session (the accepted residual until 14).
- Every other name, a symlink leaving the directory, or a missing file is a
  404, the same bytes the mount answered.

PrivateStaticFiles supplies ETag and conditional handling. Only a current
version earns private browser caching. Unversioned files, stale links and
scan previews always revalidate.

The route is registered with GET and HEAD (G150: `@router.get` would answer
HEAD with 405), and included ahead of every other router, where the mount
stood (G119).
"""

import os

from fastapi import APIRouter, Request, Response
from starlette.concurrency import run_in_threadpool
from app.services import cover_cache
from fastapi.responses import PlainTextResponse

from app import household, row_ids
from app.database import cover_reader
from app.services import covers

router = APIRouter()

_files = None


def _static():
    """The one `PrivateStaticFiles`, built on first use. Its directory is
    never read: only `file_response` is called, with a path checked here."""
    global _files
    if _files is None:
        from app.main import PrivateStaticFiles

        _files = PrivateStaticFiles(directory=str(covers.COVERS_DIR), check_dir=False)
    return _files


def _not_found():
    return PlainTextResponse("Not Found", status_code=404)


@router.api_route("/covers/{name}", methods=["GET", "HEAD"])
async def cover(request: Request, name: str):
    if not covers._COVER_NAME.fullmatch(name):
        return _not_found()
    # An id SQLite cannot hold (a signed 64-bit INTEGER) is no row: answer it
    # as a miss before binding it, not as a 500 (diff review DR2).
    if not name.startswith("preview_") and (len(name) > 23 or not row_ids.fits_sqlite_int(int(name[:-4]))):
        return _not_found()
    if not name.startswith("preview_"):
        with cover_reader() as db:
            row = db.execute(
                "SELECT cover_path FROM items WHERE id = ? "
                "AND household_id = (SELECT household_id FROM temp._scope) "
                f"AND {household.visible_sql('items')}",
                (int(name[:-4]),),
            ).fetchone()
        if row is None or row["cover_path"] != f"covers/{name}":
            return _not_found()
    path = covers.cover_file(f"covers/{name}")
    if path is None:
        return _not_found()
    # Real-path containment, as the mount's lookup_path did: a symlink in the
    # covers directory must not lead out of it (triage codex-R13).
    real = os.path.realpath(path)
    root = os.path.realpath(covers.COVERS_DIR)
    if os.path.commonpath([real, root]) != root:
        return _not_found()
    info = os.stat(real)
    tag = cover_cache.version(info)
    size = request.query_params.get("w")
    if (size in ("120", "240") and request.query_params.get("v") == tag
            and not name.startswith("preview_")):
        # Distinct validators prevent an original's conditional response or
        # byte range from being used for a resized representation.
        headers = {"Cache-Control": "private, max-age=2592000, immutable",
                   "Vary": "Cookie", "ETag": f'"thumb1-{tag}-{size}"'}
        if request.headers.get("if-none-match") == headers["ETag"]:
            return Response(status_code=304, headers=headers)
        try:
            data = cover_cache.resident(real, tag, int(size))
            if data is None:
                data = await run_in_threadpool(cover_cache.read, real, tag, int(size))
        except OSError:
            return _not_found()
        if data is None:
            return PlainTextResponse("Cover changed", status_code=409, headers={"Cache-Control": "no-store"})
        headers["Content-Length"] = str(len(data))
        mime = "image/jpeg"
        if data.startswith(b"RIFF") and data[8:12] == b"WEBP":
            mime = "image/webp"
        elif data.startswith(b"\x89PNG"):
            mime = "image/png"
        elif data.startswith(b"GIF"):
            mime = "image/gif"
        return Response(data if request.method == "GET" else b"", headers=headers, media_type=mime)
    response = _static().file_response(real, info, request.scope)
    if name.startswith("preview_") or request.query_params.get("v") != tag:
        return response
    response.headers["Cache-Control"] = "private, max-age=2592000, immutable"
    response.headers.add_vary_header("Cookie")
    if response.status_code != 200 or request.method != "GET" or "range" in request.headers:
        return response
    try:
        data = await run_in_threadpool(cover_cache.read, real, tag)
    except OSError:
        return _not_found()
    if data is None:
        return PlainTextResponse("Cover changed", status_code=409, headers={"Cache-Control": "no-store"})
    return Response(data, headers=dict(response.headers))
