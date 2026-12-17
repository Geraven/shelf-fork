import json
import re
from unittest.mock import AsyncMock
from xml.etree import ElementTree as ET

import httpx
import pytest

from app.routers import pages
from app.services import bnf, collection_metadata as metadata, metadata_refresh as refresh, provider_result
from tests.conftest import _insert_item


@pytest.fixture(autouse=True)
def physical(monkeypatch):
    monkeypatch.setenv("SHELF_COLLECTION_MODE", "1")


def test_detail_and_read(admin_client, db):
    a = _insert_item(db, media_type="comic", isbn=None)
    b = _insert_item(db, publisher="Maison", language="fr", publish_year=2020)
    db.commit()
    for item in (a, b):
        html = admin_client.get(f"/item/{item}").text
        assert re.findall('data-field="([^"]+)"', html) == [
            "type", "language", "publisher", "year", "isbn", "pages", "series", "number"]
        assert 'aria-label="Non renseigné"' in html
        assert 'id="item-copies"' not in html and '/reads"' not in html
    for status, pressed in (("read", "true"), ("", "false")):
        result = admin_client.post(f"/api/items/{a}/reading-status", data={"status": status})
        assert f'aria-pressed="{pressed}"' in result.text


def test_gate(admin_client, db, monkeypatch):
    with monkeypatch.context() as m:
        def reject(*args, **kwargs):
            pytest.fail("series loaded before selection")
        m.setattr(pages, "series_list", reject)
        for url in ("/to-buy", "/to-buy?book_group=invalid"):
            html = admin_client.get(url).text
            assert "purchase-start" in html and "volume-cover" not in html
    _insert_item(db, title="Le Parc jurassique", authors="Michael Crichton",
                 owned=1, series_name="Jurassic Park", series_position=1)
    db.commit()
    for group in ("books", "bd", "comics", "manga", "all"):
        html = admin_client.get("/to-buy?book_group=" + group).text
        assert ("Le Monde perdu" in html) == (group in ("books", "all"))


def test_publication_not_printing():
    record = ET.fromstring(f"""<record xmlns="{bnf.MXC_NS}">
      <datafield tag="200"><subfield code="a">Une histoire</subfield></datafield>
      <datafield tag="214" ind2="3"><subfield code="c">Imprimeur</subfield><subfield code="d">2021</subfield></datafield>
      <datafield tag="214" ind2="0"><subfield code="c">Maison</subfield><subfield code="d">2019</subfield></datafield>
      <datafield tag="330"><subfield code="a">{'Résumé ' * 14}</subfield></datafield>
    </record>""")
    data = bnf._parse_record(record)
    assert (data["publisher"], data["publish_year"]) == ("Maison", 2019)
    assert data["description"].startswith("Résumé")


@pytest.mark.asyncio
async def test_edition(db, monkeypatch):
    item = _insert_item(db, isbn="9782747028554", series_position=4, language="fr")
    db.commit()
    job = next(v for v in refresh.candidates(db, False).values() if v["id"] == item)
    for provider, data in ((bnf, {"publisher": "A", "language": "en"}),
                           (metadata.sudoc, {"series_position": 3, "publisher": "B"}),
                           (metadata.googlebooks, {"publisher": "C", "publish_year": 2011, "page_count": -2})):
        monkeypatch.setattr(provider, "lookup", AsyncMock(return_value=provider_result.found("test", data)))
    assert not await metadata.edition(dict(job, provisional=True), None)
    bnf.lookup.assert_not_called()
    patch = await metadata.edition(job, None)
    assert patch == {"publisher": "C", "publish_year": 2011}
    assert bnf.lookup.call_args.kwargs["exact_isbn"]
    db.execute("UPDATE items SET publisher='Manuel' WHERE id=?", (item,))
    db.commit()
    assert refresh.apply_book(db, job, patch)
    db.commit()
    assert tuple(db.execute("SELECT publisher,publish_year FROM items WHERE id=?", (item,)).fetchone()) == ("Manuel", 2011)
    db.execute("UPDATE items SET isbn=NULL WHERE id=?", (item,))
    db.commit()
    assert not refresh.apply_book(db, job, {"page_count": 200})


@pytest.mark.asyncio
async def test_series(db, monkeypatch):
    _insert_item(db, series_name="La mer", authors="Jane Doe", owned=1)
    db.commit()
    job = next(v for v in refresh.candidates(db, True).values() if v.get("name") == "La mer")
    article = dict(type="standard", revision=22, title="La mer",
                   extract="La mer est une série de romans de Jane Doe publiée en plusieurs volumes.")
    monkeypatch.setattr(metadata.outbound, "fetch_capped", AsyncMock(return_value=(
        httpx.Response(200), json.dumps(article).encode())))
    assert not await metadata.series("La mer", "John Doe", None)
    result = await metadata.series("La mer", "Jane Doe", None)
    assert result and refresh.apply_series(db, job, result)
    db.commit()
    assert not refresh.apply_series(db, job, result)


def test_manual_comic_synopsis(db, admin_client, monkeypatch):
    item = _insert_item(db, media_type="comic", isbn="9782747028554")
    db.commit()
    desc = "Une histoire " * 8
    lookup = AsyncMock(return_value=provider_result.found("bnf", {"description": desc}))
    monkeypatch.setattr(bnf, "lookup", lookup)
    path = f"/api/items/{item}/fetch-synopsis"
    assert admin_client.post(path).json()["ok"]
    assert not admin_client.post(path).json()["ok"]
    lookup.assert_awaited_once()
    assert lookup.call_args.kwargs["exact_isbn"]
    assert db.execute("SELECT description FROM items WHERE id=?", (item,)).fetchone()[0] == desc.strip()


@pytest.mark.asyncio
async def test_ambiguous_google_edition(monkeypatch):
    book = {"volumeInfo": {"title": "Titre", "industryIdentifiers": [
        {"identifier": "9782747028554"}, {"identifier": "9782253132905"}]}}
    response = httpx.Response(200, json={"items": [book]})
    monkeypatch.setattr(metadata.googlebooks.outbound, "fetch", AsyncMock(return_value=response))
    result = await metadata.googlebooks.lookup("9782747028554", None, exact_isbn=True, unique_edition=True)
    assert not result.found


def test_unconfirmed_csv(db):
    item = _insert_item(db, source="csv_import", isbn="9782747028554", series_name="Série provisoire")
    db.commit()
    assert not any(v.get("id") == item or v.get("name") == "Série provisoire"
                   for v in refresh.candidates(db, True).values())
