from xml.etree import ElementTree

import pytest

from app.services import publication_dates, series_completeness, series_reference
from app.services.publication_dates import publication_label
from tests.conftest import _insert_item
from tests.test_series_reference import _marc_record


@pytest.mark.parametrize(("raw", "expected"), [
    ("2024-02-29", "29/02/2024"), ("2023-02-29", None), ("2023-04-00", "04/2023"),
    ("2023-00-00", "2023"), ("2024-12", "12/2024"), ("2023-13", None), (None, None),
])
def test_date_precision(raw, expected):
    assert publication_label({"release_date": raw}) == expected


def test_catalogue_dates():
    root = ElementTree.Element("records")
    record = _marc_record("x", 1, "First Moon")
    root.append(record)
    for year, expected in [("DL 2018", "2018"), ("2019", None)]:
        field = ElementTree.SubElement(record.find("recordData/record"), "datafield", tag="214")
        ElementTree.SubElement(field, "subfield", code="d").text = year
        book = next(series_reference._catalogued_volumes(root, "Moon Saga"))[2]
        assert publication_label(book) == expected
    issue = {"number": "1", "key_date": "2021-08-01"}
    assert publication_label(series_reference._gcd_issue(issue)) is None
    assert publication_label(series_reference._gcd_issue({**issue, "on_sale_date": "2021-07-12"})) == "12/07/2021"


def test_reference_dates_have_sources_and_valid_precision():
    data = publication_dates._DATES
    for group in (data["isbn"], *data["fr"].values()):
        for entry in group.values():
            assert entry["source"].startswith("https://")
            assert publication_label({"release_date": entry["date"]})


def test_edition_date_and_csv():
    book = {"title": "Yggdrasil", "source": "bibliography"}
    assert publication_label(book, None, "Thorgal") == "13/11/2026"
    assert publication_label(book, None, "Other") is None
    assert publication_label({**book, "isbn": "9782747028554"}, None, "Thorgal") is None
    local = {"isbn": "9791026820659", "publish_year": 2021}
    assert publication_label({}, local) == "26/11/2021"
    assert publication_label({}, {**local, "provisional": True}) is None
    assert publication_label({"isbn": "9782747028554"}, local) is None
    assert publication_label({"isbn": local["isbn"], "release_date": "2021-12-01"}) == "01/12/2021"


def test_wishlist_year_and_owned_exclusion():
    item = dict(id=1, title="Moon", series_position=1, owned=0, wishlisted=1,
                hardcover_book_id=None, publish_year=2019)
    book = dict(title="Moon", series_position=1, hardcover_book_id=None)
    assert series_completeness.local_volumes([item])[0]["publication_label"] == "2019"
    for owned in (0, 1):
        row = series_completeness.build_result("Moon", [book], [{**item, "owned": owned}], None)["books"][0]
        assert row.get("publication_label") == (None if owned else "2019")
    assert "publication_label" not in book


def test_dates_visible_on_both_pages(admin_client, db):
    _insert_item(db, title="Légende", authors="David Gemmell", isbn=None, owned=1,
                 series_name="Cycle de Drenaï", series_position=1)
    db.commit()
    purchases = admin_client.get("/to-buy?book_group=all").text
    assert "Parution · 26/11/2001" in purchases
    assert "Parution inconnue" in purchases
    page = admin_client.get("/series/Cycle%20de%20Drena%C3%AF").text
    assert "26/11/2001" in page and "volumeDetail.publication_label" in page
