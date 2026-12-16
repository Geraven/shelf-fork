from datetime import date, timedelta
import re
from unittest.mock import AsyncMock

import pytest

from app.services import bibliography as bib, library_catalogue, series_discovery as watch
from app.services.series_list import series_list
from tests.conftest import _insert_item


def seed(db):
    _insert_item(db, title="Jeux de guerre", authors="Tom Clancy", owned=1, isbn=None, series_name="Jack Ryan")
    _insert_item(db, title="Sur ordre", authors="Tom Clancy", owned=1, isbn="9782253170679")
    for n, code in enumerate(("9782226141767", "9782226141811"), 1):
        _insert_item(db, title=f"Red Rabbit — tome {n}", authors="Tom Clancy", owned=1,
                     series_name="Red Rabbit", series_position=n, isbn=code)
    db.commit()


def revision(client, name="Jack Ryan"):
    page = client.get("/series/" + name)
    assert page.status_code == 200
    return re.search('name="version" value="([^"]+)"', page.text)[1]


def check(client, name="Jack Ryan"):
    return client.get("/api/series/check", params={"name": name, "online": True}).json()


def test_linked_volumes_and_goals(admin_client, db):
    seed(db)
    result = check(admin_client)
    assert result["total"] - result["missing"] == 4
    parts = [b for b in result["books"] if b["title"].startswith("Sur ordre")]
    assert [b["status"] for b in parts] == ["missing", "owned"]
    assert not any(b["kind"] == "suite" for b in result["books"])
    data = dict(name="Jack Ryan", version=revision(admin_client), action="settings",
                goal="limit", limit="2", mode="fixed", state="continued", closed="1")
    assert admin_client.post("/api/series/reference", data=data).status_code == 200
    assert admin_client.post("/api/series/reference", data=data).status_code == 409
    assert check(admin_client)["total"] == 2
    assert not library_catalogue.acquisitions(db, series_list(db))
    assert db.execute("SELECT COUNT(*) FROM items_live").fetchone()[0] == 4
    assert check(admin_client, "Red Rabbit")["missing"] == 0


def test_manual_book_and_future_release(editor_client, db):
    _insert_item(db, title="Un", series_name="Test", isbn=None, owned=1)
    db.commit()
    def submit(**extra):
        data = dict(name="Test", version=revision(editor_client, "Test"), action="add",
                    number="1", title="Un", lang="fr", kind="original")
        return editor_client.post("/api/series/reference", data={**data, **extra})
    assert submit(url="javascript:alert(1)").status_code == 400
    assert submit(isbn="123").status_code == 400
    assert submit().status_code == 200
    assert submit().status_code == 400
    assert submit(number="2", title="Deux", release_date="2099-12-01").status_code == 200
    assert submit(number="3", title="Three", lang="vo").status_code == 200
    assert check(editor_client, "Test")["total"] == 1
    assert check(editor_client, "Test")["missing"] == 0
    assert submit(action="edit", index="1", number="2", title="Deux").status_code == 200
    assert check(editor_client, "Test")["missing"] == 1
    assert submit(action="remove", index="1").status_code == 200
    assert check(editor_client, "Test")["missing"] == 0


def test_viewer_cannot_edit(viewer_client, db):
    seed(db)
    assert 'name="version"' not in viewer_client.get("/series/Jack Ryan").text
    assert viewer_client.post("/api/series/reference", data={"name": "Jack Ryan"}).status_code == 403


def test_cycle_data():
    assert len(bib.CYCLES) == 6
    for name, cycle in bib.CYCLES.items():
        p = bib.profile(name, [dict(authors=cycle["author"])], {})
        assert p["managed"] and not bib.profile(name, [dict(authors="Other")], {})["managed"]
        assert len({bib.series_number.for_row(b) for b in p["books"]}) == len(p["books"])
        assert all(not b.get("isbn") or bib.isbn.canonical_isbn_pair(b["isbn"]) for b in p["books"])
        assert not any(b.get("lang") == "vo" for b in bib.selected(p))


async def test_discovery_does_not_replace_verified_books(monkeypatch):
    p = bib.profile("Dirk Pitt", [dict(authors="Clive Cussler")], {})
    count = len(bib.selected(p))
    monkeypatch.setattr(watch, "_publisher", AsyncMock(side_effect=ValueError))
    monkeypatch.setattr(watch, "_google", AsyncMock(side_effect=ValueError))
    monkeypatch.setattr(watch, "_bnf", AsyncMock(return_value=[
        watch._candidate("Dragon", "fr", ""), watch._candidate("Nouveau", "fr", "", number=27)]))
    assert await watch.discover("Dirk Pitt", p)
    assert [b["title"] for b in p["suggestions"]] == ["Nouveau"]
    assert len(bib.selected(p)) == count and not watch.due(p)
    p["checked"] = (date.today() - timedelta(days=30)).isoformat()
    p["attempt"] = p["checked"]
    assert watch.due(p)
    p["mode"] = "manual"
    assert not watch.due(p) and watch.due(p, True)
    p["mode"] = "fixed"
    assert not watch.due(p, True)
    monkeypatch.setattr(watch, "_bnf", AsyncMock(side_effect=ValueError))
    assert not await watch.discover("Dirk Pitt", p)
    assert len(p["suggestions"]) == 1 and len(bib.selected(p)) == count


async def test_publisher_reports_vo_without_renumbering_french_edition(monkeypatch):
    from httpx import Response
    raw = b'<div class="title"><a href="/books/123/story/">Tom Clancy New Story</a></div><h5>Book 31</h5>'
    monkeypatch.setattr(watch.outbound, "fetch_capped", AsyncMock(return_value=(Response(200), raw)))
    result = await watch._publisher(None, "Jack Ryan")
    assert result[0]["lang"] == "vo" and result[0]["title"] == "New Story"
    assert result[0]["series_position"] is None and result[0]["kind"] == "suite"


def test_monthly_suggestions_need_confirmation_and_survive_failures(admin_client, db, monkeypatch):
    seed(db)
    monkeypatch.setattr(watch, "_publisher", AsyncMock(return_value=[]))
    monkeypatch.setattr(watch, "_google", AsyncMock(side_effect=ValueError))
    monkeypatch.setattr(watch, "_bnf", AsyncMock(return_value=[
        watch._candidate("La suite", "fr", "https://catalogue.bnf.fr/", number=31)]))
    url = "/api/series/reference"
    before = check(admin_client)["total"]
    assert admin_client.post(url, data=dict(name="Jack Ryan", action="discover")).status_code == 200
    assert check(admin_client)["total"] == before
    assert "La suite" in admin_client.get("/series").text
    data = dict(name="Jack Ryan", action="accept", index="0", version=revision(admin_client),
                number="31", title="La suite", lang="fr", kind="suite")
    assert admin_client.post(url, data=data).status_code == 200
    assert check(admin_client)["total"] == before
    assert admin_client.post(url, data=dict(name="Jack Ryan", action="settings", goal="all",
        state="continued", mode="manual", version=revision(admin_client))).status_code == 200
    assert any(b["title"] == "La suite" for b in check(admin_client)["books"])


def test_missing_anchor_does_not_authorize_provisional_cycle():
    assert not bib.profile("Dirk Pitt", [dict(authors="Clive Cussler", provisional=True)], {})["managed"]


async def test_publisher_reprint_and_collected_editions_are_filtered(monkeypatch):
    from httpx import Response
    raw = ('<div class="title"><a href="/books/321/sea/">Clive Cussler’s The Devil’s Sea</a>'
           '</div><h5>Book 26</h5>').encode()
    monkeypatch.setattr(watch.outbound, "fetch_capped", AsyncMock(return_value=(Response(200), raw)))
    found = await watch._publisher(None, "Dirk Pitt")
    p = bib.profile("Dirk Pitt", [dict(authors="Clive Cussler")], {})
    found.append(watch._candidate("La trilogie de Dirk Pitt", "fr", ""))
    assert not watch.combine(p, found)
