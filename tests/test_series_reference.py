from unittest.mock import AsyncMock
from xml.etree import ElementTree

import httpx
import pytest

from app.services import series_reference, tags
from app.services.series_list import series_list
from tests.conftest import _insert_item


def _marc_record(authority, number, title):
    record = ElementTree.Element("record")
    marc = ElementTree.SubElement(ElementTree.SubElement(record, "recordData"), "record")
    for tag, values in (
        ("200", {"a": title}),
        ("461", {"0": authority, "t": "Moon Saga", "v": str(number)}),
    ):
        field = ElementTree.SubElement(marc, "datafield", tag=tag)
        for code, text in values.items():
            ElementTree.SubElement(field, "subfield", code=code).text = text
    return record


def _catalogue(rows):
    root = ElementTree.Element("searchRetrieveResponse")
    ElementTree.SubElement(root, "numberOfRecords").text = str(len(rows))
    records = ElementTree.SubElement(root, "records")
    records.extend(_marc_record(*row) for row in rows)
    return httpx.Response(200), ElementTree.tostring(root)


def test_online_series_uses_numbered_catalogue_and_reconciles_cache(admin_client, db, monkeypatch):
    fetch = AsyncMock(return_value=_catalogue([
        ("real", 1, "First Moon"),
        ("real", 2, "Blue Moon"),
        ("real", 3, "Red Moon"),
        ("real", 4, "Last Moon"),
        ("different", 1, "The Queen"),
        ("different", 5, "The King"),
    ]))
    monkeypatch.setattr(series_reference.outbound, "fetch_capped", fetch)

    def add(title, number, label=None):
        _insert_item(db, title=title, isbn=None, owned=1, series_name="Moon Saga",
                     series_position=number, series_label=label)
        db.commit()

    add("First Moon", 1)
    add("Blue Moon (part one)", 2, "2a")
    add("Red Moon", 3)
    url = "/api/series/check"
    params = {"name": "Moon Saga", "online": True}
    assert 'data-auto-check="1"' in admin_client.get("/series/Moon%20Saga").text
    result = admin_client.get(url, params=params).json()
    assert result["source"] == "bnf"
    assert result["total"] == 4
    assert [(b["series_position"], b["title"]) for b in result["books"] if b["status"] == "missing"] == [
        (2, "Blue Moon"), (4, "Last Moon"),
    ]
    assert fetch.await_count == 1
    assert fetch.call_args.args[1] == series_reference.BNF_URL
    assert "First Moon" not in fetch.call_args.kwargs["params"]["query"]

    add("Last Moon", 4)
    detail = admin_client.get("/series/Moon%20Saga")
    assert 'data-reference-source="bnf"' in detail.text
    assert series_list(db, name="Moon Saga")[0]["hc_missing"] == 1
    assert fetch.await_count == 1

    fetch.return_value = (httpx.Response(503), b"")
    assert not admin_client.get(url, params=params).json()["ok"]
    assert 'data-reference-source="bnf"' in admin_client.get("/series/Moon%20Saga").text


@pytest.mark.asyncio
async def test_conflicting_editions_with_equal_evidence_are_rejected(monkeypatch):
    monkeypatch.setattr(series_reference.outbound, "fetch_capped", AsyncMock(return_value=_catalogue([
        ("edition1", 1, "First Moon"), ("edition1", 2, "Blue Moon"),
        ("edition2", 1, "First Moon"), ("edition2", 2, "Fall of the Moon"),
    ])))
    local = [{"title": "First Moon", "series_position": 1, "media_type": "book"}]
    assert await series_reference.get_series_books("Moon Saga", local) is None


@pytest.mark.asyncio
async def test_comics_reference_can_extend_matching_print_catalogue(monkeypatch):
    def books(source, titles):
        return [
            {"title": title, "series_position": number, "source": source}
            for number, title in enumerate(titles, 1)
        ]

    titles = ["First Moon", "Blue Moon"]
    bnf = books("bnf", titles)
    gcd = books("gcd", titles + ["Red Moon"])
    monkeypatch.setattr(series_reference, "_bnf_books", AsyncMock(return_value=bnf))
    comics_db = AsyncMock(return_value=gcd)
    monkeypatch.setattr(series_reference, "_gcd_books", comics_db)
    local = [{"title": "First Moon", "series_position": 1, "media_type": "comic"}]
    assert await series_reference.get_series_books("Moon Saga", local) == gcd
    comics_db.return_value = books("gcd", ["First Moon", "Fall of the Moon", "Red Moon"])
    assert await series_reference.get_series_books("Moon Saga", local) == bnf



@pytest.mark.asyncio
async def test_tagged_comic_keeps_only_documented_published_issues(monkeypatch):
    async def page(_client, path, **params):
        if path == "series/":
            assert params["language"] == "fr"
            return {"results": [{"id": 5, "name": "Moon Saga"}]}
        if params["page"] == 1:
            return {"next": "present", "results": [
                {"number": "0"},
                {"number": "1", "title": "First Moon"},
            ]}
        assert params["page"] == 2
        return {"results": [
            {"number": "2", "key_date": "2021-08-00"},
            {"number": "3", "on_sale_date": "9999-01"},
            {"number": "4", "title": "Variant Cover", "variant_of": 5},
        ]}

    monkeypatch.setattr(series_reference, "_gcd_page", page)
    monkeypatch.setattr(series_reference, "_bnf_books", AsyncMock(return_value=None))
    local = [{"title": "First Moon", "series_position": 1, "media_type": "book", "language": "fr"}]
    books = await series_reference.get_series_books("Moon Saga", local, include_comics=True)
    assert [(b["series_position"], b["title"]) for b in books] == [(1, "First Moon"), (2, "Moon Saga #2")]


def test_shorter_fallback_cannot_discard_cached_comics(admin_client, db, monkeypatch):
    item_id = _insert_item(db, title="First Moon", isbn=None, owned=1, series_name="Moon Saga",
                           series_position=1, media_type="book")
    tags.attach_tags(db, item_id, ["BD"])
    db.commit()
    entries = [
        {"title": title, "series_position": position, "source": "gcd", "hardcover_book_id": None}
        for position, title in enumerate(("First Moon", "Blue Moon", "Last Moon"), 1)
    ]
    reference = AsyncMock(side_effect=[entries, [{**book, "source": "bnf"} for book in entries[:2]]])
    monkeypatch.setattr(series_reference, "get_series_books", reference)
    params = {"name": "Moon Saga", "online": True}
    for _ in range(2):
        result = admin_client.get("/api/series/check", params=params).json()
        assert (result["source"], result["missing"]) == ("gcd", 2)
    assert reference.call_args.kwargs["include_comics"] is True
    assert series_list(db, name="Moon Saga")[0]["hc_total"] == 3


def test_bnf_volume_retains_checked_isbn():
    root = _marc_record("X", 2, "Second Moon")
    field = ElementTree.SubElement(root.find("recordData/record"), "datafield", tag="010")
    ElementTree.SubElement(field, "subfield", code="a").text = "978-2-84565-902-5"
    assert list(series_reference._catalogued_volumes(root, "Moon Saga"))[0][2]["isbn"] == "9782845659025"


def test_volume_art_is_scoped_and_cached(admin_client, db, monkeypatch):
    from app.services import volume_art, library_catalogue
    _insert_item(db, title="Le Parc jurassique", authors="Michael Crichton", isbn=None, owned=1,
                 series_name="Jurassic Park", series_position=1)
    db.commit()
    row = library_catalogue.acquisitions(db, series_list(db))[0]["missing"][0]
    fetch = AsyncMock(return_value=b"cover")
    monkeypatch.setattr(volume_art, "_fetch", fetch)
    monkeypatch.setattr(volume_art, "_cache", volume_art.OrderedDict())
    assert admin_client.get(row["art_path"] + "x").status_code == 404
    assert admin_client.get(row["art_path"]).content == b"cover"
    assert admin_client.get(row["art_path"]).content == b"cover"
    fetch.assert_awaited_once()
    assert fetch.call_args.args[0]["title"] == "Le Monde perdu"
    assert "volume-cover?" in admin_client.get("/to-buy?book_group=all").text


@pytest.mark.asyncio
async def test_catalogue_with_gaps_or_truncated_before_local_volume_is_not_a_total(monkeypatch):
    fetch = AsyncMock()
    monkeypatch.setattr(series_reference.outbound, "fetch_capped", fetch)
    local = [dict(title="First Moon", series_position=1), dict(title="Part", series_position=2)]
    for numbers in [(1,), (1, 2, 4)]:
        fetch.return_value = _catalogue([("real", n, "First Moon" if n == 1 else "Moon") for n in numbers])
        assert await series_reference._bnf_books("Moon Saga", local) is None


@pytest.mark.asyncio
async def test_verified_album_fallback_keeps_numbering_and_allows_new_releases(monkeypatch):
    online = AsyncMock(return_value=None)
    monkeypatch.setattr(series_reference, "_online_books", online)
    for name, author, first, total in [("XIII", "Vance", "Le Jour du soleil noir", 30),
                                      ("Thorgal", "Rosiński", "La Magicienne trahie", 44)]:
        row = dict(authors=author, title=first, series_position=1)
        books = await series_reference.get_series_books(name, [row])
        assert len(books) == total and books[-1]["series_position"] == total
        assert not await series_reference.get_series_books(name, [dict(row, provisional=True)])
        assert not await series_reference.get_series_books(name, [dict(row, series_position=2)])
        online.return_value = books + [dict(title="Next", series_position=total + 1)]
        assert len(await series_reference.get_series_books(name, [row])) == total + 1
        online.return_value = None
