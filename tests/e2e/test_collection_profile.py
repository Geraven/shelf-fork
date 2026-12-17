import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import _boot_server, _run_setup_wizard, assert_page_clean, insert_item
from tests.e2e.test_store_pwa import _login


@pytest.mark.e2e
def test_collection_mobile(upc_stub, browser):
    env = {"SHELF_COLLECTION_MODE": "1", "SHELF_DISABLE_METADATA_REFRESH": "1"}
    with _boot_server(env, clear_env=("SHELF_I18N",), upc_stub_url=upc_stub["url"]) as server:
        credentials = _run_setup_wizard(browser, server["url"])
        insert_item(server["data_dir"], title="Le Parc jurassique", authors="Michael Crichton",
                    series_name="Jurassic Park", media_type="book", owned=1, series_position=1)
        ctx = browser.new_context(viewport={"width": 375, "height": 812}, locale="fr-BE")
        try:
            page = _login(server, ctx, credentials)
            page.goto(server["url"] + "/to-buy")
            expect(page.locator(".purchase-start")).to_be_visible()
            expect(page.locator(".volume-cover")).to_have_count(0)
            page.locator('.purchase-start a[href$="book_group=books"]').click()
            board = page.get_by_test_id("acquisition-board")
            expect(board).to_contain_text("Le Monde perdu")
            board.locator('a.volume-thumb[href*="/item/"]').first.click()
            expect(page.locator(".collection-fields")).to_be_visible()
            expect(page.locator('[data-field="publisher"] dd')).to_have_text("—")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            button = page.locator("#reading-status-section button")
            button.click()
            expect(button).to_have_text("Lu")
            page.locator('a[href*="/to-buy?book_group=books"]').first.click()
            expect(board).to_be_visible()
            board.locator('a.volume-thumb[href*="/item/"]').first.click()
            page.locator('a[href*="/edit?"]').first.click()
            expect(page.locator("#item-edit-form")).to_be_visible()
            expect(page.locator("#location_id")).to_be_hidden()
            expect(page.locator("#reading_status")).to_be_hidden()
            expect(page.locator("#date_started")).to_be_hidden()
            assert_page_clean(page)
        finally:
            ctx.close()
