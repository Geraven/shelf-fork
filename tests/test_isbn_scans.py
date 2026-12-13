from uuid import uuid4

import pytest

from app.routers import isbn_scans
from app.services import covers, provider_result
from tests.conftest import _insert_item, signed_in

API = "/api/isbn-scans"
ISBN = "9780441013593"
ISBN10 = "0441013597"


def capture(client, code=ISBN, action="review", key=None):
    response = client.post(API, json={"isbn": code, "action": action, "capture_key": str(key or uuid4())})
    assert response.status_code == 200, response.text
    return response.json()


def process(client, scan, action=None):
    response = client.post(f"{API}/{scan['id']}/process", json={"action": action})
    assert response.status_code == 200, response.text
    return response.json()


def test_capture_is_private_and_idempotent(editor_client, editor_user, admin_user, viewer_user, db):
    assert editor_client.put(f"{API}/preference", json={"action": "copy"}).status_code == 200
    key = uuid4()
    first = capture(editor_client, ISBN10, "copy", key)
    assert capture(editor_client, ISBN, "copy", key) == first
    second = capture(editor_client, ISBN)
    assert first["isbn"] == second["isbn"] == ISBN
    assert first["id"] != second["id"]
    saved = editor_client.get(API).json()
    assert saved["action"] == "copy"
    assert [row["id"] for row in saved["scans"]] == [first["id"], second["id"]]
    assert db.execute("SELECT COUNT(*) FROM items_live").fetchone()[0] == 0
    signed_in(editor_client, admin_user)
    assert editor_client.get(API).json() == {"action": "review", "scans": []}
    assert editor_client.post(f"{API}/{first['id']}/process", json={}).status_code == 404
    signed_in(editor_client, viewer_user)
    assert editor_client.get(API).status_code == 403
    signed_in(editor_client, editor_user)
    assert editor_client.delete(f"{API}/{first['id']}").status_code == 200
    assert process(editor_client, first) == {"status": "discarded"}


def test_processing_the_same_copy_receipt_only_adds_one(editor_client, db):
    item_id = _insert_item(db, title="Dune", isbn=ISBN)
    db.commit()
    scan = capture(editor_client, ISBN, "copy")
    assert process(editor_client, scan) == {"status": "copy_added", "item_id": item_id}
    assert process(editor_client, scan) == {"status": "copy_added", "item_id": item_id}
    assert editor_client.get(API).json()["scans"] == []
    assert db.execute("SELECT COUNT(*) FROM copies_live WHERE item_id = ?", (item_id,)).fetchone()[0] == 2


@pytest.mark.parametrize("with_cover,with_description", [(True, False), (False, True), (True, True), (False, False)])
def test_refresh_writes_only_fields_found_for_the_scan(editor_client, db, monkeypatch, with_cover, with_description):
    item_id = _insert_item(db, title="Dune", isbn=ISBN)
    old_cover = covers.COVERS_DIR / f"{item_id}.jpg"
    old_cover.write_bytes(b"old")
    covers.set_item_cover(db, item_id, f"covers/{item_id}.jpg", touch=False)
    db.execute("UPDATE items SET description = 'Old synopsis' WHERE id = ?", (item_id,))
    db.commit()

    async def lookup(code, target, client, api_key, directory):
        assert (code, target) == (ISBN, item_id)
        if with_cover:
            (directory / old_cover.name).write_bytes(b"new")
        return "New synopsis" if with_description else None, f"covers/{old_cover.name}" if with_cover else None

    monkeypatch.setattr(isbn_scans, "_refresh_fields", lookup)
    scan = capture(editor_client, action="refresh")
    result = process(editor_client, scan)
    assert result["status"] == ("updated" if with_cover or with_description else "no_update")
    assert old_cover.read_bytes() == (b"new" if with_cover else b"old")
    current = db.execute("SELECT title, description FROM items_live WHERE id = ?", (item_id,)).fetchone()
    assert tuple(current) == ("Dune", "New synopsis" if with_description else "Old synopsis")


def test_unknown_stays_pending_and_can_be_added_later(editor_client, db, monkeypatch):
    metadata = None

    async def lookup(*args, **kwargs):
        return metadata, "openlibrary", {}, provider_result.no_match("openlibrary")

    monkeypatch.setattr(isbn_scans.items_common, "_lookup_metadata", lookup)
    scan = capture(editor_client)
    assert process(editor_client, scan) == {"status": "not_found"}
    assert editor_client.get(API).json()["scans"][0]["result"] == {"status": "not_found"}
    metadata = {"title": "Dune"}
    result = process(editor_client, scan)
    assert result["status"] == "added"
    assert process(editor_client, scan) == result
    assert db.execute("SELECT COUNT(*) FROM items_live").fetchone()[0] == 1


def test_review_leaves_existing_isbn_pending_until_the_action_is_chosen(editor_client, db):
    item_id = _insert_item(db, title="Dune", isbn=ISBN)
    db.commit()
    scan = capture(editor_client)
    assert process(editor_client, scan) == {"status": "duplicate", "item_id": item_id}
    assert [row["id"] for row in editor_client.get(API).json()["scans"]] == [scan["id"]]
    assert process(editor_client, scan, "copy") == {"status": "copy_added", "item_id": item_id}
    assert editor_client.get(API).json()["scans"] == []
