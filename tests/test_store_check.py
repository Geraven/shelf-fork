"""Bookstore verification never enqueues a purchase."""
from unittest.mock import AsyncMock

from app.routers import items_common
from tests.conftest import _insert_item


def test_verify_shortcut(admin_client):
    assert '/store?check=1' in admin_client.get('/').text
    assert 'isbn-input' in admin_client.get('/store?check=1').text


def test_verify_edition_and_distinct_volume(admin_client, db, monkeypatch):
    book = dict(title="Terra incognita", authors="Arleston", series_name="Ythaq", series_position=1)
    _insert_item(db, **book, media_type="comic", owned=1, isbn="9782070360024")
    db.commit()
    lookup = AsyncMock(return_value=(book, "bnf", {}, None))
    monkeypatch.setattr(items_common, "_lookup_metadata", lookup)
    path = "/api/store/check?code="
    assert admin_client.get(path + "123").json()["status"] == "invalid"
    assert admin_client.get(path + "9782070360024").json()["status"] == "owned"
    lookup.assert_not_called()
    before = admin_client.get("/api/store/data?check=1").json()
    assert admin_client.get(path + "9782845659025").json()["status"] == "edition"
    assert lookup.call_args.kwargs["exact_isbn"]
    book["title"] = "Contradictory album"
    assert admin_client.get(path + "9782845659025").json()["status"] == "unknown"
    book["title"] = "Terra incognita"
    book["series_position"] = 2
    assert admin_client.get(path + "9782845659025").json()["status"] == "unknown"
    assert admin_client.get("/api/store/data?check=1").json()["items"] == before["items"]


def test_preview_identifies_album_without_series(admin_client, monkeypatch):
    from app.services import store_club

    code = "9791026823384"
    url = "/api/store/check?preview=true&code=" + code
    book = {"title": "Le zoo", "authors": "Scott Snyder, Nick Dragotta"}
    lookup = AsyncMock(return_value=(book, "bnf", {}, None))
    fallback = AsyncMock(return_value=None)
    monkeypatch.setattr(items_common, "_lookup_metadata", lookup)
    monkeypatch.setattr(store_club, "lookup", fallback)
    result = admin_client.get(url).json()
    assert result["status"] == "absent" and result["title"] == "Le zoo"
    fallback.assert_not_awaited()
    lookup.return_value = (None, None, {}, None)
    assert admin_client.get(url).json()["status"] == "unknown"
    fallback.return_value = {"title": "Batman Silence 2", "authors": "Jeph Loeb"}
    result = admin_client.get(url.replace(code, "9791026853848")).json()
    assert result["status"] == "absent" and result["title"] == "Batman Silence 2"
    assert fallback.await_args.args[1] == "9791026853848"


async def test_club_exact_paper_edition_only():
    import json

    import httpx

    from app.services import store_club

    code = "9791026853848"
    edition = {"isbn": code, "bookFormat": "http://schema.org/Book", "name": "Batman Silence 2"}
    book = {"@type": "Book", "workExample": edition, "author": [{"name": "Jeph Loeb"}]}

    def respond(request):
        if request.url.path.startswith("/p/-"):
            return httpx.Response(302, headers={"Location": "/p/batman-" + code})
        return httpx.Response(200, text='<script type="application/ld+json">' + json.dumps(book) + '</script>')

    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        assert await store_club.lookup(client, code) == {"title": edition["name"], "authors": "Jeph Loeb"}
        edition["bookFormat"] = "http://schema.org/EBook"
        assert await store_club.lookup(client, code) is None
        edition.update(isbn="9791026823384", bookFormat="http://schema.org/Book")
        assert await store_club.lookup(client, code) is None
