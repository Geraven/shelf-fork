from unittest.mock import AsyncMock

import httpx
import pytest

from app.services import cover_queue, cover_recovery, covers, outbound, series_reference
from tests.conftest import _insert_item


@pytest.mark.asyncio
async def test_google_quota_pauses_only_google_until_retry_after(monkeypatch):
    requested = []

    def respond(request):
        requested.append(request.url.host)
        if request.url.host == "www.googleapis.com":
            return httpx.Response(429, headers={"Retry-After": "120"})
        return httpx.Response(200, content=b"cover")

    monkeypatch.setattr(outbound, "acquire", AsyncMock())
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        url = "https://www.googleapis.com/books/v1/volumes"
        assert (await outbound.fetch(client, "GET", url)).status_code == 429
        assert (await outbound.fetch(client, "GET", url)).status_code == 429
        response, data = await outbound.fetch_capped(client, "https://covers.openlibrary.org/b/id/1-L.jpg", max_bytes=100)
        assert response.status_code == 200 and data == b"cover"
        assert requested == ["www.googleapis.com", "covers.openlibrary.org"]
        outbound._quota_until["Google Books"] -= 121
        assert (await outbound.fetch(client, "GET", url)).status_code == 429

    assert requested.count("www.googleapis.com") == 2



@pytest.mark.asyncio
async def test_google_quota_pause_isolated_by_api_key_for_all_fetches(monkeypatch):
    requested = []

    def respond(request):
        key = request.headers.get("X-Goog-Api-Key")
        requested.append(key)
        if key in (None, "limited-key"):
            return httpx.Response(429)
        return httpx.Response(200, content=b"data")

    monkeypatch.setattr(outbound, "acquire", AsyncMock())
    url = "https://www.googleapis.com/books/v1/volumes"
    old_headers = {"X-Goog-Api-Key": "limited-key"}
    new_headers = {"x-goog-api-key": "working-key"}
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        assert (await outbound.fetch(client, "GET", url)).status_code == 429
        assert (await outbound.fetch(client, "GET", url, headers=old_headers)).status_code == 429
        blocked, _ = await outbound.fetch_capped(client, url, max_bytes=100, headers=old_headers)
        assert blocked.status_code == 429
        response, data = await outbound.fetch_capped(client, url, max_bytes=100, headers=new_headers)
    assert (response.status_code, data) == (200, b"data")
    assert requested == [None, "limited-key", "working-key"]


@pytest.mark.asyncio
async def test_old_covers_are_reserved_and_deferred_across_worker_reset(db, monkeypatch):
    old = _insert_item(db, title="Old novel", isbn=None, created_at="2020-01-01")
    _insert_item(db, title="Dismissed", isbn=None, cover_review_dismissed=1)
    _insert_item(db, title="Already covered", isbn=None, cover_path="covers/existing.jpg")
    _insert_item(db, title="Other media", isbn=None, media_type="dvd")
    db.commit()

    assert cover_queue.enqueue_due_covers() == 1
    cover_queue.reset()
    assert cover_queue.enqueue_due_covers() == 0
    db.execute("UPDATE items SET cover_retry_at = '2020-01-01' WHERE id = ?", (old,))
    db.commit()
    assert cover_queue.enqueue_due_covers() == 1
    resolver = AsyncMock(return_value=None)
    monkeypatch.setattr(cover_recovery, "recover", resolver)
    assert not await cover_queue.process_one(None)
    assert resolver.await_args.args[0] == old
    days = db.execute(
        "SELECT julianday(cover_retry_at) - julianday('now') FROM items WHERE id = ?", (old,)
    ).fetchone()[0]
    assert 0.99 < days <= 1
    assert cover_queue.enqueue_due_covers() == 0


@pytest.mark.asyncio
async def test_gcd_recovery_requires_unique_matching_edition(db, tmp_path, monkeypatch):
    item_id = _insert_item(db, title="Les archers", isbn=None, media_type="comic",
                           language="fr", series_name="Thorgal", series_position=9)
    db.commit()
    url = "https://files1.comics.org/img/gcd/covers_by_id/example.jpg"
    book = {"title": "Les archers", "cover_url": url, "isbn": None}
    get_issues = AsyncMock(return_value=[(1, 9, book), (1, 10, book)])
    monkeypatch.setattr(series_reference, "_gcd_rows", get_issues)
    monkeypatch.setattr(covers, "COVERS_DIR", tmp_path)

    async def download(item, code, cover_url, cover_id, client, *, destination):
        assert cover_url == url
        (destination / f"{item}.jpg").write_bytes(b"fixture cover")
        return f"covers/{item}.jpg"

    monkeypatch.setattr(covers, "download_cover", download)
    assert await cover_recovery.recover(item_id, None, {}) == f"covers/{item_id}.jpg"
    saved = db.execute("SELECT cover_path, isbn FROM items WHERE id = ?", (item_id,)).fetchone()
    assert tuple(saved) == (f"covers/{item_id}.jpg", None)
    assert (tmp_path / f"{item_id}.jpg").read_bytes() == b"fixture cover"

    get_issues.return_value.append((2, 9, {**book, "cover_url": url + "?other=1"}))
    duplicate = _insert_item(db, title="Les archers", isbn=None, media_type="comic",
                              language="fr", series_name="Thorgal", series_position=9)
    db.commit()
    assert await cover_recovery.recover(duplicate, None, {}) is None


@pytest.mark.asyncio
async def test_scheduled_cover_does_not_replace_a_concurrent_manual_cover(db, tmp_path, monkeypatch):
    item_id = _insert_item(db, title="Les archers", isbn=None, media_type="comic",
                           language="fr", series_name="Thorgal", series_position=9)
    db.commit()
    url = "https://files1.comics.org/img/gcd/covers_by_id/example.jpg"
    monkeypatch.setattr(cover_recovery, "gcd_cover", AsyncMock(return_value=url))
    monkeypatch.setattr(covers, "COVERS_DIR", tmp_path)

    async def download(item, code, cover_url, cover_id, client, *, destination):
        filename = f"{item}.jpg"
        (destination / filename).write_bytes(b"background")
        (tmp_path / filename).write_bytes(b"manual")
        db.execute("UPDATE items SET cover_path = ? WHERE id = ?", (f"covers/{filename}", item))
        db.commit()
        return f"covers/{filename}"

    monkeypatch.setattr(covers, "download_cover", download)
    assert await cover_recovery.recover(item_id, None, {}) is None
    assert (tmp_path / f"{item_id}.jpg").read_bytes() == b"manual"


@pytest.mark.asyncio
async def test_recovery_reuses_only_a_local_cover_for_the_same_edition(db, tmp_path, monkeypatch):
    item_id = _insert_item(db, title="Samarcande", isbn="9780141439587")
    _insert_item(db, title="Different edition", isbn="9780345458377", cover_path="covers/56.jpg")
    _insert_item(db, title="Same edition", isbn="0141439580", cover_path="covers/55.jpg")
    db.commit()
    monkeypatch.setattr(covers, "COVERS_DIR", tmp_path)
    local = b"\xff\xd8\xff" + b"a" * 200
    (tmp_path / "55.jpg").write_bytes(local)
    (tmp_path / "56.jpg").write_bytes(b"\xff\xd8\xff" + b"b" * 200)
    download = AsyncMock(return_value=None)
    monkeypatch.setattr(covers, "download_cover", download)
    assert await cover_recovery.recover(item_id, None, {}) == f"covers/{item_id}.jpg"
    assert (tmp_path / f"{item_id}.jpg").read_bytes() == local
    download.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("found", [True, False])
async def test_recovery_uses_epagine_by_exact_isbn_and_skips_its_placeholder(db, tmp_path, monkeypatch, found):
    code = "9791026816171"
    item_id = _insert_item(db, title="La totalité", isbn=code, media_type="comic")
    db.commit()
    monkeypatch.setattr(covers, "COVERS_DIR", tmp_path)
    monkeypatch.setattr(outbound, "acquire", AsyncMock())
    jpeg = b"\xff\xd8\xff" + b"a" * 1200
    requests = []

    def respond(request):
        requests.append(str(request.url))
        if request.url.host == "images.epagine.fr":
            if found:
                return httpx.Response(200, content=jpeg, headers={"Content-Type": "image/jpeg"})
            return httpx.Response(200, content=b"\x89PNG\r\n\x1a\n" + b"b" * 2680,
                                  headers={"Content-Type": "image/png"})
        return httpx.Response(200, content=jpeg)

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        assert await cover_recovery.recover(item_id, client, {}) == f"covers/{item_id}.jpg"
    assert (tmp_path / f"{item_id}.jpg").read_bytes() == jpeg
    epagine = "https://images.epagine.fr/171/9791026816171_1_75.jpg"
    open_library = f"https://covers.openlibrary.org/b/isbn/{code}-L.jpg"
    assert requests == ([epagine] if found else [epagine, open_library])


@pytest.mark.asyncio
async def test_gcd_without_an_issue_title_still_requires_a_unique_series_and_number(db, monkeypatch):
    item_id = _insert_item(db, title="Les archers", isbn=None, media_type="comic",
                           language="fr", series_name="Thorgal", series_position=9)
    row = db.execute(cover_recovery._CATALOGUE_FIELDS, (item_id,)).fetchone()
    url = "https://files1.comics.org/img/gcd/covers_by_id/example.jpg"
    issue = {"title": "", "isbn": None, "cover_url": url}
    provider = AsyncMock(return_value=[(1, 9, issue)])
    monkeypatch.setattr(series_reference, "_gcd_rows", provider)
    assert await cover_recovery.gcd_cover(row, {}) == url
    provider.return_value.append((2, 9, {**issue, "cover_url": url + "?other=1"}))
    assert await cover_recovery.gcd_cover(row, {}) is None
