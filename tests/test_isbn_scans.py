import json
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
    assert first["isbn"] == ISBN
    assert second == {**first, "result": None, "duplicate": True}
    saved = editor_client.get(API).json()
    assert saved["action"] == "copy"
    assert [row["id"] for row in saved["scans"]] == [first["id"]]
    assert db.execute("SELECT COUNT(*) FROM items_live").fetchone()[0] == 0
    signed_in(editor_client, admin_user)
    assert editor_client.get(API).json() == {"action": "review", "scans": []}
    assert editor_client.post(f"{API}/{first['id']}/process", json={}).status_code == 404
    signed_in(editor_client, viewer_user)
    assert editor_client.get(API).status_code == 403
    signed_in(editor_client, editor_user)
    assert editor_client.delete(f"{API}/{first['id']}").status_code == 200
    assert process(editor_client, first) == {"status": "discarded"}
    assert capture(editor_client, ISBN, "copy", key) == first
    assert capture(editor_client, ISBN)["id"] != first["id"]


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
        assert (code, target["id"]) == (ISBN, item_id)
        if with_cover:
            (directory / old_cover.name).write_bytes(b"new")
        return ("New synopsis" if with_description else None,
                f"covers/{old_cover.name}" if with_cover else None, {})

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



def test_lookup_quota_stays_pending_and_can_be_retried(editor_client, db, monkeypatch):
    result = provider_result.rate_limited("google", status=429)

    async def lookup(*args, **kwargs):
        return result.payload, result.provider, {}, result

    monkeypatch.setattr(isbn_scans.items_common, "_lookup_metadata", lookup)
    scan = capture(editor_client)
    assert process(editor_client, scan) == {"status": "quota"}
    assert editor_client.get(API).json()["scans"][0]["result"] == {"status": "quota"}
    assert db.execute("SELECT COUNT(*) FROM items_live").fetchone()[0] == 0
    result = provider_result.found("google", {"title": "Dune"})
    assert process(editor_client, scan)["status"] == "added"



@pytest.mark.parametrize("requested,medium,category", [
    ("auto", "comic", True), ("book", "book", False), ("manga", "manga", False),
])
def test_isbn_queue_classifies_only_automatic_scans(editor_client, db, monkeypatch, requested, medium, category):
    metadata = {"title": "Histoire illustrée", "media_type_hint": "comic", "book_category_tag": "BD"}

    async def lookup(*args, **kwargs):
        return metadata, "bnf", {}, provider_result.found("bnf", metadata)

    monkeypatch.setattr(isbn_scans.items_common, "_lookup_metadata", lookup)
    response = editor_client.post(API, json={"isbn": ISBN, "action": "refresh",
                                            "capture_key": str(uuid4()), "media_type": requested})
    assert response.status_code == 200
    receipt = response.json()
    assert db.execute("SELECT media_type FROM pending_isbn_scans WHERE id=?", (receipt["id"],)).fetchone()[0] == requested
    result = process(editor_client, receipt)
    assert result["status"] == "added"
    assert db.execute("SELECT media_type FROM items_live WHERE id=?", (result["item_id"],)).fetchone()[0] == medium
    tag = db.execute("SELECT t.name FROM tags_live t JOIN item_tags it ON it.tag_id=t.id WHERE it.item_id=?",
                     (result["item_id"],)).fetchone()
    assert bool(tag) is category
    if category:
        assert tag["name"] == "BD"


def test_immediate_automatic_scan_files_a_comic_and_reuses_it(editor_client, db, monkeypatch):
    metadata = {"title": "Histoire illustrée", "media_type_hint": "comic"}

    async def lookup(*args, **kwargs):
        return metadata, "bnf", {}, provider_result.found("bnf", metadata)

    monkeypatch.setattr(isbn_scans.items_common, "_lookup_metadata", lookup)
    for expected in ("added", "duplicate"):
        response = editor_client.post("/api/scan", data={"isbn": ISBN, "media_type": "auto"})
        assert response.status_code == 200
        assert f'data-scan-status="{expected}"' in response.text
    rows = db.execute("SELECT title, media_type FROM items_live WHERE isbn=?", (ISBN,)).fetchall()
    assert [tuple(row) for row in rows] == [(metadata["title"], "comic")]


def test_sudoc_volume_title_links_a_comic_without_isbn(editor_client, db, monkeypatch):
    code = "9782302000513"
    original = _insert_item(db, title="Histoires trolles", authors="Christophe Arleston", media_type="comic", isbn=None)
    db.commit()
    metadata = {"title": "Trolls de Troy", "part_title": "Histoires trolles", "authors": "Christophe Arleston"}

    async def lookup(*args, **kwargs):
        return metadata, "sudoc", {}, provider_result.found("sudoc", metadata)

    monkeypatch.setattr(isbn_scans.items_common, "_lookup_metadata", lookup)
    scan = capture(editor_client, code, "refresh")
    assert process(editor_client, scan) == {"status": "linked", "item_id": original}
    row = db.execute("SELECT title, media_type, isbn FROM items_live WHERE id = ?", (original,)).fetchone()
    assert tuple(row) == ("Histoires trolles", "comic", code)
    assert db.execute("SELECT COUNT(*) FROM items_live").fetchone()[0] == 1


def test_review_leaves_existing_isbn_pending_until_the_action_is_chosen(editor_client, db):
    item_id = _insert_item(db, title="Dune", isbn=ISBN)
    db.commit()
    scan = capture(editor_client)
    assert process(editor_client, scan) == {"status": "duplicate", "item_id": item_id}
    assert [row["id"] for row in editor_client.get(API).json()["scans"]] == [scan["id"]]
    assert process(editor_client, scan, "copy") == {"status": "copy_added", "item_id": item_id}
    assert editor_client.get(API).json()["scans"] == []


@pytest.fixture
def book_metadata(monkeypatch):
    metadata = {"title": "Reine des batailles", "authors": "David Gemmell",
                "publish_year": 2018, "publisher": "Éditeur", "page_count": 384}

    async def lookup(code, token, client, *, google_api_key=None, exact_isbn=False):
        assert code == ISBN and exact_isbn
        return metadata, "openlibrary", {}, provider_result.found("openlibrary", metadata)

    monkeypatch.setattr(isbn_scans.items_common, "_lookup_metadata", lookup)
    monkeypatch.setattr(isbn_scans.cover_queue, "enqueue", lambda *args: None)
    return metadata


@pytest.mark.parametrize("authors,media_type", [("David Gemmell", "book"), (None, "book"),
                                               ("David Gemmell", "comic")])
def test_refresh_attaches_isbn_to_same_record_and_keeps_copies(editor_client, db, book_metadata, authors, media_type):
    original = _insert_item(db, title="REINE DES BATAILLES", authors=authors,
                            isbn=None, media_type=media_type, description="Note existante")
    copies = db.execute("SELECT id FROM copies_live WHERE item_id = ?", (original,)).fetchall()
    db.commit()

    scan = capture(editor_client, action="refresh")
    assert process(editor_client, scan) == {"status": "linked", "item_id": original}
    assert process(editor_client, scan) == {"status": "linked", "item_id": original}
    row = db.execute("SELECT * FROM items_live WHERE id = ?", (original,)).fetchone()
    assert (row["isbn"], row["isbn10"]) == (ISBN, ISBN10)
    assert row["authors"] == "David Gemmell"
    assert row["title"] == "REINE DES BATAILLES"
    assert row["media_type"] == media_type
    assert row["description"] == "Note existante"
    assert (row["publish_year"], row["publisher"], row["page_count"]) == (2018, "Éditeur", 384)
    assert db.execute("SELECT COUNT(*) FROM items_live").fetchone()[0] == 1
    assert db.execute("SELECT id FROM copies_live WHERE item_id = ?", (original,)).fetchall() == copies


@pytest.mark.parametrize("original_isbn,media_type,authors", [
    ("9780141439587", "book", "David Gemmell"),
    (None, "ebook", "David Gemmell"),
    (None, "book", "Another Author"),
])
def test_refresh_creates_new_edition_when_original_is_not_eligible(
    editor_client, db, book_metadata, original_isbn, media_type, authors
):
    original = _insert_item(db, title=book_metadata["title"], authors=authors,
                            isbn=original_isbn, media_type=media_type)
    db.commit()
    result = process(editor_client, capture(editor_client, action="refresh"))
    assert result["status"] == "added" and result["item_id"] != original
    assert db.execute("SELECT isbn FROM items_live WHERE id = ?", (original,)).fetchone()[0] == original_isbn
    assert db.execute("SELECT COUNT(*) FROM items_live").fetchone()[0] == 2


@pytest.mark.parametrize("title,author,series,position,metadata", [
    ("Aaricia", "Jean Van Hamme / Grzegorz Rosiński", "Thorgal", 14,
     {"title": "Thorgal, tome 14", "subtitle": "Aaricia", "authors": "Jean Van Hamme, Grzegorz Rosiński"}),
    ("Géants", "Jean Van Hamme / Grzegorz Rosiński", "Thorgal", 22,
     {"title": "Thorgal T22", "subtitle": "Géants", "authors": "Grzegorz Rosiński, Jean Van Hamme"}),
    ("Le Mal bleu", "Jean Van Hamme", "Thorgal", 25,
     {"title": "Thorgal, tome 25", "authors": "Jean Van Hamme"}),
    ("Enchaînés — Saison 1 — tome 1", "Joël Callède / Gihef", "Enchaînés — Saison 1", 1,
     {"title": "Le tentateur", "authors": "Joël Callède, Gihef"}),
    ("Enchaînés — Saison 2 — tome 1", "Joël Callède / Gihef", "Enchaînés — Saison 2", 1,
     {"title": "Tourments", "authors": "Joël Callède, Gihef"}),
])
def test_refresh_links_normalized_volume(editor_client, db, book_metadata, title, author, series, position, metadata):
    original = _insert_item(db, title=title, authors=author, series_name=series,
                            series_position=position, isbn=None, media_type="comic")
    book_metadata.update(metadata)
    db.commit()
    assert process(editor_client, capture(editor_client, action="refresh")) == {
        "status": "linked", "item_id": original,
    }
    row = db.execute("SELECT title, isbn, series_name FROM items_live WHERE id = ?", (original,)).fetchone()
    assert tuple(row) == (title, ISBN, series)


def test_refresh_does_not_guess_between_two_bare_records(editor_client, db, book_metadata):
    for media_type in ("book", "comic"):
        _insert_item(db, title=book_metadata["title"], authors=book_metadata["authors"],
                     isbn=None, media_type=media_type)
    db.commit()
    scan = capture(editor_client, action="refresh")
    assert process(editor_client, scan) == {"status": "ambiguous_title"}
    assert editor_client.get(API).json()["scans"][0]["id"] == scan["id"]
    assert db.execute("SELECT COUNT(*) FROM items_live WHERE isbn IS NOT NULL").fetchone()[0] == 0



def test_refresh_replaces_a_provider_series_heading_with_the_verified_volume(editor_client, db, monkeypatch):
    original = _insert_item(db, title="Chroniques", isbn=ISBN, source="bnf")
    custom = _insert_item(db, title="Mon titre local", isbn="9780345458377", source="manual")
    db.commit()

    async def refresh(*args):
        return None, None, {"title": "Les Étoiles", "volume_heading": "Chroniques",
                            "series_name": "Chroniques", "series_position": 3}

    monkeypatch.setattr(isbn_scans, "_refresh_fields", refresh)
    assert process(editor_client, capture(editor_client, action="refresh"))["item_id"] == original
    assert process(editor_client, capture(editor_client, "9780345458377", "refresh"))["item_id"] == custom
    updated = db.execute("SELECT title, series_name, series_position FROM items_live WHERE id = ?", (original,)).fetchone()
    assert tuple(updated) == ("Les Étoiles", "Chroniques", 3)
    assert db.execute("SELECT title FROM items_live WHERE id = ?", (custom,)).fetchone()[0] == "Mon titre local"


def test_refresh_on_exact_isbn_fills_placeholder_title_and_author(editor_client, db, monkeypatch):
    original = _insert_item(db, title=f"Unknown — ISBN {ISBN}", authors=None, isbn=ISBN)
    db.commit()

    async def refresh(*args):
        return None, None, {"title": "Dark Moon", "authors": "David Gemmell", "publish_year": 1996}

    monkeypatch.setattr(isbn_scans, "_refresh_fields", refresh)
    result = process(editor_client, capture(editor_client, action="refresh"))
    assert (result["status"], result["item_id"], result["details"]) == ("updated", original, True)
    row = db.execute("SELECT title, authors, publish_year FROM items_live WHERE id = ?", (original,)).fetchone()
    assert tuple(row) == ("Dark Moon", "David Gemmell", 1996)


def test_legacy_csv_code_is_not_proof_of_ownership(admin_client, db, monkeypatch):
    from app.services import duplicates
    item = _insert_item(db, title="Wrong title", authors="A", isbn=ISBN, source="csv_import", owned=1)
    db.commit()
    response = admin_client.post("/api/scan", data={"isbn": ISBN, "media_type": "book", "mode": "add"})
    assert "Unverified CSV ISBN" in response.text
    copies = db.execute("SELECT id FROM copies_live WHERE item_id=?", (item,)).fetchall()
    scan = capture(admin_client, action="refresh")
    assert process(admin_client, scan)["status"] == "csv_conflict"
    assert not db.execute("SELECT finished FROM pending_isbn_scans WHERE id=?", (scan["id"],)).fetchone()[0]
    assert process(admin_client, scan, "copy")["status"] == "csv_conflict"
    assert db.execute("SELECT id FROM copies_live WHERE item_id=?", (item,)).fetchall() == copies
    assert duplicates.catalogue_review(db, "isbn", 1)[1][0]["item"]["id"] == item
    assert admin_client.get("/api/store/data?check=1").json()["items"] == []

    async def lookup(*args, **kwargs):
        return {"title": "Different book", "authors": "B"}, "bnf", {}, None

    monkeypatch.setattr(isbn_scans.items_common, "_lookup_metadata", lookup)
    assert admin_client.get("/api/store/check?code=" + ISBN).json()["status"] == "unknown"


def test_completed_link_confirms_only_that_csv_entry(admin_client, db, book_metadata):
    item = _insert_item(db, title=book_metadata["title"], authors=book_metadata["authors"],
                        isbn=None, source="csv_import", owned=1)
    db.commit()
    assert process(admin_client, capture(admin_client, action="refresh")) == {"status": "linked", "item_id": item}
    assert admin_client.get("/api/store/check?code=" + ISBN).json()["status"] == "owned"
    assert process(admin_client, capture(admin_client))["status"] == "duplicate"


def test_headings_and_unsafe_scan_candidates(db, admin_client):
    from app.services import book_identity as identity
    _insert_item(db, title="La Croisade du désespoir", isbn=None, authors="Joe Dever")
    _insert_item(db, title="L’Apprenti assassin", isbn=None, authors="Robin Hobb")
    _insert_item(db, title="Rainbow Six", authors="Tom Clancy", isbn=None, series_name="Rainbow Six", series_position=1)
    meta = dict(title="Loup Solitaire n°15", subtitle="La Croisade du désespoir",
                authors="Un livre dont vous êtes le héros")
    assert identity.volume_identity(meta).number == "15"
    assert identity.refresh_candidate(db, "book", meta) is False
    assert identity.refresh_candidate(db, "book", dict(title="L’Assassin royal", subtitle="L’Apprenti assassin",
                                                       authors="Robin Hobb"))["title"] == "L’Apprenti assassin"
    assert identity.refresh_candidate(db, "book", dict(title="Rainbow Six", authors="Tom Clancy")) is False


def test_historical_csv_refresh_requires_a_completed_matching_receipt(admin_client, db):
    from app.services import duplicates

    item = _insert_item(db, title="Scanned book", authors="A", isbn=ISBN, source="csv_import", owned=1)
    db.commit()
    scan = capture(admin_client, action="refresh")

    def receipt(status="updated", *, target=item, code=ISBN, finished=True):
        result = json.dumps({"status": status, "item_id": target})
        db.execute("UPDATE pending_isbn_scans SET isbn=?, finished=?, result=? WHERE id=?",
                   (code, finished, result, scan["id"]))
        db.commit()
        return isbn_scans._item(db, ISBN, "book")["provisional"]

    assert receipt("duplicate")
    assert receipt("no_update")
    assert receipt(finished=False)
    assert receipt(target=item + 1)
    assert receipt(code="9780441172719")
    assert not receipt()
    assert not duplicates.catalogue_review(db, "isbn", 1)[1]
    assert admin_client.get("/api/store/check?code=" + ISBN).json()["status"] == "owned"
    assert process(admin_client, capture(admin_client))["status"] == "duplicate"
