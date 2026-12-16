import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import insert_item
from tests.e2e.test_store_pwa import _login, _wait_for_sw_control

pytestmark = pytest.mark.e2e


def test_mobile_verify(live_server, browser, setup_admin):
    insert_item(live_server["data_dir"], title="La Voie des rois, partie 1",
                isbn="9782253132905", series_name="Les Archives de Roshar",
                authors="Brandon Sanderson", series_position=1, owned=1)
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, locale="fr-BE")
    try:
        page = _login(live_server, ctx, setup_admin)
        with page.expect_response("**/api/store/data?check=1"):
            page.goto(live_server["url"] + "/store?check=1")
        _wait_for_sw_control(page)
        ctx.set_offline(True)
        page.reload()
        def scan(code):
            page.locator("#isbn-input").fill(code)
            page.get_by_test_id("check-button").click()

        scan("9782253083733")
        selected = page.locator("#verify-volumes [aria-current]")
        expect(selected).to_contain_text("Partie 2")
        expect(page.locator("#verify-detail")).to_contain_text("Tome 3 (partie 2)")
        expect(selected).to_contain_text("Non possédé")
        expect(page.locator("#verify-volumes [data-status=owned]")).to_have_count(1)
        expect(selected).to_be_in_viewport(ratio=0.95)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        scan("9782253132905")
        expect(page.locator("#verify-series")).to_be_hidden()
        scan("9782070360024")
        expect(page.locator("#verify-series")).to_be_hidden()
        assert not page.evaluate("localStorage.getItem('shelf-store-queue')")
    finally:
        ctx.close()
