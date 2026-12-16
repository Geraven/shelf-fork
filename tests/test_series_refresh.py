from datetime import date
from unittest.mock import AsyncMock

import httpx

from app.services import series_refresh, series_reference, urban_comics
from tests.conftest import _insert_item


async def test_background_refresh_after_scan_and_no_rewrite(db, monkeypatch):
    from app.routers import series
    _insert_item(db, title="First Moon", isbn=None, owned=1, series_name="Moon Saga", series_position=1)
    db.commit()
    books = [dict(title=title, series_position=i, hardcover_book_id=None, source="bnf")
             for i, title in enumerate(["First Moon", "Second Moon"], 1)]
    lookup = AsyncMock(return_value=books)
    monkeypatch.setattr(series_reference, "get_series_books", lookup)
    queue = series_refresh.Queue()
    queue.scan(db)
    await queue.step()
    assert db.execute("SELECT hc_missing FROM series_meta_live").fetchone()[0] == 1
    queue.scan(db)
    assert not queue.pending
    _insert_item(db, title="Second Moon", isbn=None, owned=1, series_name="Moon Saga", series_position=2)
    db.commit()
    queue.scan(db)
    await queue.step()
    assert db.execute("SELECT hc_missing FROM series_meta_live").fetchone()[0] == 0
    queue.scan(db, force=True)
    queue.scan(db, force=True)
    monkeypatch.setattr(series, "_upsert_series_check", lambda *args: (_ for _ in ()).throw(AssertionError()))
    await queue.step()
    assert not queue.manual and not queue.failed and lookup.await_count == 3


def test_manual_refresh_progress(admin_client, db, monkeypatch):
    from collections import defaultdict
    monkeypatch.setattr(series_refresh, "queues", defaultdict(series_refresh.Queue))
    _insert_item(db, title="First Moon", isbn=None, owned=1, series_name="Moon Saga", series_position=1)
    db.commit()
    assert "/api/series/refresh-progress" in admin_client.get("/settings").text
    assert "refresh-all" in admin_client.get("/api/series/refresh-progress").text
    assert "0 / 1" in admin_client.post("/api/series/refresh-all").text
    assert "0 / 1" in admin_client.get("/api/series/refresh-progress").text


async def test_urban_only_released_standard_editions(monkeypatch):
    codes = ["9791026823391", "9791026824091", "9791026855880"]
    async def fetch(client, url, **kwargs):
        n = int(url[-2])
        year = date.today().year + (1 if n == 3 else -1)
        page = f"<h1>Absolute Superman Tome {n}</h1>Date de sortie :</b> 13 novembre {year} EAN :</b> {codes[n-1]}"
        page += "".join(f'href="https://www.urban-comics.com/produit/absolute-superman-tome-{i}/"'
                        for i in [1, 2, 3, "4-edition-pulps"])
        return httpx.Response(200), page.encode()
    monkeypatch.setattr(urban_comics.outbound, "fetch_capped", fetch)
    rows = [dict(isbn=codes[0], series_position=1)]
    books = await urban_comics.published("Absolute Superman", rows)
    assert [b["isbn"] for b in books] == codes[:2]
    rows[0]["isbn"] = codes[1]
    assert await urban_comics.published("Absolute Superman", rows) is None


CLASSIC = ["9782365771917", "9782365772044"]
NOMAD = ["9791026826545", "9791026826187"]


async def _urban_page(client, url, **kwargs):
    number = int(url[-2])
    nomad = "urban-comics-nomad-" in url
    prefix = "Urban Comics Nomad : " if nomad else ""
    isbn = (NOMAD if nomad else CLASSIC)[number - 1]
    page = f'<h1 id="titre-album">{prefix}Blackest Night tome {number}</h1>'
    page += f'Date de sortie :</b> 25 août 2023 EAN :</b> {isbn}'
    page += f'href="{url[:-2]}{3 - number}/"'.replace(".com/", ".com/produit/")
    page += 'href="https://www.urban-comics.com/blackest-night-tome-3/"' if nomad else ""
    return httpx.Response(200), page.encode()


async def test_blackest_night_uses_only_the_matching_collection(monkeypatch):
    monkeypatch.setattr(urban_comics.outbound, "fetch_capped", _urban_page)
    for codes in (CLASSIC, NOMAD):
        for number in (1, 2):
            rows = [dict(isbn=codes[number - 1], series_position=number)]
            books = await urban_comics.published("Blackest Night", rows)
            assert [b["isbn"] for b in books] == codes
            assert all(("nomad-" in b["reference_url"]) == (codes == NOMAD) for b in books)
    assert not await urban_comics.published("Blackest Night", [
        dict(isbn=NOMAD[0], series_position=1), dict(isbn=CLASSIC[1], series_position=2)])
    assert not await urban_comics.published("Blackest Night", [
        dict(isbn=NOMAD[0], series_position=1, provisional=True)])


def test_nomad_check_saves_verified_volumes_and_preserves_cache_on_failure(admin_client, db, monkeypatch):
    for number, code in enumerate(NOMAD, 1):
        _insert_item(db, title="Blackest night", media_type="comic", isbn=code, owned=1,
                     series_name="Blackest Night", series_position=number)
    db.commit()
    monkeypatch.setattr(series_reference, "_bnf_books", AsyncMock(return_value=None))
    monkeypatch.setattr(series_reference, "_gcd_books", AsyncMock(return_value=None))
    monkeypatch.setattr(urban_comics.outbound, "fetch_capped", _urban_page)

    def check():
        return admin_client.get("/api/series/check", params={"name": "Blackest Night", "online": True}).json()

    result = check()
    assert result["source"] == "urban" and result["total"] == 2 and result["missing"] == 0
    assert [b["isbn"] for b in result["books"]] == NOMAD
    saved = db.execute("SELECT hc_books FROM series_meta_live").fetchone()[0]
    monkeypatch.setattr(urban_comics.outbound, "fetch_capped", AsyncMock(side_effect=httpx.ConnectError("offline")))
    assert "could not be reached" in check()["message"]

    async def classic_only(client, url, **kwargs):
        if "nomad-" in url:
            return httpx.Response(404), b""
        return await _urban_page(client, url, **kwargs)

    monkeypatch.setattr(urban_comics.outbound, "fetch_capped", classic_only)
    assert "another edition" in check()["message"]
    assert db.execute("SELECT hc_books FROM series_meta_live").fetchone()[0] == saved


def test_confirmed_edition_overrides_translated_heading_but_not_provisional():
    row = dict(title="Traduction", isbn=NOMAD[0], series_position=1)
    volumes = [("A", 1, dict(title="Original", isbn=NOMAD[0])),
               ("B", 1, dict(title="Traduction", isbn=CLASSIC[0]))]
    assert series_reference.select_volumes(volumes, [row]) == [volumes[0][2]]
    row["provisional"] = True
    assert series_reference.select_volumes(volumes, [row]) == [volumes[1][2]]


def test_archived_runs_require_confirmed_consistent_codes():
    from app.services import published_series
    for name, (_, codes) in published_series._RUNS.items():
        for n, code in enumerate(codes, 1):
            row = dict(isbn=code, series_position=n)
            books = published_series.for_series(name, [row])
            assert [book["isbn"] for book in books] == list(codes)
            assert not published_series.for_series(name, [dict(row, provisional=True)])
            assert not published_series.for_series(name, [dict(row, series_position=n + 1)])
            assert not published_series.for_series(name, [row, dict(row, isbn=NOMAD[0])])


async def test_nomad_annual_links(monkeypatch):
    codes = {"un": "9791026856207", "deux": "9791026856252"}

    async def read(client, url, **kwargs):
        if "-annee-" not in url:
            return httpx.Response(404), b""
        root, year = url.rstrip("/").rsplit("-", 1)
        page = f"<h1>Urban Comics Nomad : Injustice Année {year}</h1>"
        page += f"Date de sortie :</b> 25 août 2023 EAN :</b> {codes[year]}"
        page += "".join(f'href="{root}-{y}/"' for y in codes)
        return httpx.Response(200), page.encode()

    monkeypatch.setattr(urban_comics.outbound, "fetch_capped", read)
    books = await urban_comics.published("Injustice", [dict(isbn=codes["deux"], series_position=2)])
    assert [book["isbn"] for book in books] == list(codes.values())
