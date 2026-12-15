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
