"""Check the real browser cache with no Playwright routing (which disables it)."""
from pathlib import Path

import pytest
from PIL import Image

from tests.e2e.conftest import insert_item


@pytest.mark.e2e
def test_gallery_reuses_only_current_thumbnail(live_server, authed_page):
    page = authed_page
    page.set_viewport_size({"width": 360, "height": 780})
    base, directory = live_server["url"], Path(live_server["data_dir"])
    item = insert_item(directory, title="Cache test", isbn=None, media_type="book", owned=1)
    import sqlite3
    with sqlite3.connect(directory / "shelf.db") as db:
        db.execute("UPDATE items SET cover_path=? WHERE id=?", (f"covers/{item}.jpg", item))
    path = directory / "covers" / f"{item}.jpg"
    path.parent.mkdir(exist_ok=True)
    Image.new("RGB", (480, 720), "navy").save(path)

    def visit():
        page.goto(base + "/catalogue")
        img = page.locator(f'img[src*="/covers/{item}.jpg?"]')
        img.scroll_into_view_if_needed()
        img.evaluate("el => el.decode()")
        assert img.evaluate("el => el.naturalWidth") == 240
        return img.evaluate("el => [el.src, performance.getEntriesByName(el.src)[0].transferSize]")

    url, size = visit()
    assert size > 0
    page.goto(base + f"/item/{item}")
    assert visit() == [url, 0]
    Image.new("RGB", (500, 750), "red").save(path)
    page.goto(base + f"/item/{item}")
    changed, size = visit()
    assert changed != url and size > 0
