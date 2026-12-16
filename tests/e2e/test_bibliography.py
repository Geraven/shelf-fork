"""Mobile reference choices must survive actual HTMX submissions."""
import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import insert_item

pytestmark = pytest.mark.e2e


def test_mobile_reference_editor(live_server, authed_page):
    page = authed_page
    page.set_viewport_size({"width": 360, "height": 780})
    insert_item(live_server["data_dir"], title="Vixen 03", authors="Clive Cussler",
                series_name="Dirk Pitt", media_type="book", owned=1, isbn=None)
    page.goto(live_server["url"] + "/series/Dirk%20Pitt")
    panel = page.locator("#bibliographie")
    panel.locator(":scope > summary").click()
    panel.locator("select[name=mode]").select_option("fixed")
    panel.locator("select[name=goal]").select_option("limit")
    panel.locator("input[name=limit]").fill("4")
    with page.expect_navigation():
        panel.get_by_text("Enregistrer le suivi", exact=True).click()
    expect(panel.locator("select[name=mode]")).to_have_value("fixed")
    expect(panel.locator("input[name=limit]")).to_have_value("4")
    if not panel.locator("select[name=mode]").is_visible():
        panel.locator(":scope > summary").click()
    panel.get_by_text("Modifier", exact=True).first.click()
    edit = page.locator("#reference-form")
    edit.locator("input[name=title]").fill("Titre de test")
    with page.expect_navigation():
        edit.locator("button").click()
    expect(panel.locator(".bib-line").first).to_contain_text("Titre de test")
    assert panel.evaluate("el => el.scrollWidth <= el.clientWidth + 1")
