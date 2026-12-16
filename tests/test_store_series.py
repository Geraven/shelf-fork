from unittest.mock import AsyncMock

import pytest

from app.routers import items_common
from app.services import series_reference, volume_art
from tests.conftest import _insert_item

CODE = "9782845659025"
URL = "/api/store/check?preview=true&code=" + CODE


def setup_scan(monkeypatch, books, **fields):
    metadata = dict(title="Bleu", series_name="Lune", authors="A. Soleil", series_position=2)
    metadata.update(fields)
    monkeypatch.setattr(items_common, "_lookup_metadata", AsyncMock(return_value=(metadata, "bnf", {}, None)))
    lookup = AsyncMock(return_value=books)
    monkeypatch.setattr(series_reference, "get_series_books", lookup)
    return lookup


def reference():
    return [dict(title=name, source="bnf", series_position=i, hardcover_book_id=None,
                 isbn=CODE if i == 2 else None)
            for i, name in enumerate(["Rouge", "Bleu", "Vert"], 1)]


@pytest.mark.parametrize("existing", [True, False])
def test_series_strip(admin_client, db, monkeypatch, existing):
    if existing:
        _insert_item(db, title="Rouge", series_name="Lune", series_position=1,
                     authors="A. Soleil", owned=1, isbn=None)
        db.commit()
    lookup = setup_scan(monkeypatch, reference())
    before = db.execute("SELECT COUNT(*) FROM items").fetchone()[0]
    result = admin_client.get(URL).json()
    assert result["status"] == "absent"
    preview = result["series"]
    assert preview["name"] == "Lune" and preview["focus"] == 1 and not preview["partial"]
    assert [v["status"] for v in preview["volumes"]] == ["owned" if existing else "missing", "missing", "missing"]
    assert preview["volumes"][1]["cover"].endswith(CODE)
    lookup.assert_awaited_once()
    assert db.execute("SELECT COUNT(*) FROM items").fetchone()[0] == before
    assert not db.execute("SELECT 1 FROM series_meta WHERE name='Lune'").fetchone()


def test_timeout_and_other_edition(admin_client, db, monkeypatch):
    lookup = setup_scan(monkeypatch, None)
    lookup.side_effect = TimeoutError
    series = admin_client.get(URL).json()["series"]
    assert series["partial"] and series["focus"] == 1
    assert [v["number"] for v in series["volumes"]] == ["1", "2"]
    _insert_item(db, title="Bleu", series_name="Lune", series_position=2, authors="A. Soleil",
                 owned=1, isbn="9782070360024")
    db.commit()
    data = admin_client.get(URL).json()
    assert data["status"] == "edition"
    series = data["series"]
    assert series["volumes"][series["focus"]]["status"] == "missing"
    assert [v["status"] for v in series["volumes"]].count("owned") == 1


def test_known_series_offline_and_parts(admin_client, db, monkeypatch):
    name = "Les Archives de Roshar"
    _insert_item(db, title="La Voie des rois, partie 1", series_name=name, series_position=1,
                 authors="Brandon Sanderson", owned=1, isbn="9782253132905")
    db.commit()
    payload = admin_client.get("/api/store/data?check=1").json()
    wanted = next(w for w in payload["wanted"] if "9782253132912" in w["codes"])
    strip = payload["previews"][wanted["preview"]]
    assert strip["name"] == name
    assert strip["volumes"][wanted["focus"]]["number"] == "1 (partie 2)"
    assert strip["volumes"][0]["status"] == "owned"
    assert len(payload["previews"]) == 1
    assert "previews" not in admin_client.get("/api/store/data").json()
    lookup = setup_scan(monkeypatch, None, title="La Voie des rois, partie 2", authors="Brandon Sanderson",
                        series_name=name, series_position=1, series_label="1 (partie 2)")
    series = admin_client.get(URL).json()["series"]
    assert series["focus"] == 1
    lookup.assert_not_called()


def test_no_series_and_invalid_cover(admin_client, monkeypatch):
    lookup = setup_scan(monkeypatch, None, series_name=None, series_position=None)
    assert not admin_client.get(URL).json()["series"]
    lookup.assert_not_called()
    thumbnail = AsyncMock(return_value=b"image")
    monkeypatch.setattr(volume_art, "thumbnail", thumbnail)
    assert admin_client.get("/api/store/cover/123").status_code == 404
    thumbnail.assert_not_called()
    assert admin_client.get("/api/store/cover/" + CODE).content == b"image"
