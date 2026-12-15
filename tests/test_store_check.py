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
