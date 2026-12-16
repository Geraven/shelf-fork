import time

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import _boot_server, _run_setup_wizard, assert_page_clean, insert_item, attach_page_guard
from tests.e2e.test_store_pwa import _login, _wait_for_sw_control

pytestmark = pytest.mark.e2e


def test_mobile_verify(upc_stub, browser):
    ctx = browser.new_context(viewport={"width": 375, "height": 812}, locale="fr-BE")
    try:
        # Stop the server too. Chromium can leave workers online even when
        # Playwright disconnects the page.
        with _boot_server(None, clear_env=("SHELF_I18N",), upc_stub_url=upc_stub["url"]) as live_server:
            credentials = _run_setup_wizard(browser, live_server["url"])
            insert_item(live_server["data_dir"], title="La Voie des rois, partie 1",
                        isbn="9782253132905", series_name="Les Archives de Roshar",
                        authors="Brandon Sanderson", series_position=1, owned=1)
            page = _login(live_server, ctx, credentials)
            wait_for_copy(page)
            _wait_for_sw_control(page)
            deadline = time.monotonic() + 10
            while not page.evaluate("""async () => {
                const shell = await caches.match('/store');
                return shell && (await shell.text()).includes('lang="fr"');
            }"""):
                assert time.monotonic() < deadline
                page.wait_for_timeout(100)
            assert_page_clean(page)
            page.close()
        ctx.set_offline(True)
        # No visit to /store. Even a fresh tab must start Verify offline.
        page = attach_page_guard(ctx.new_page())
        page.goto(live_server["url"] + "/")
        expect(page).to_have_url(live_server["url"] + "/store?check=1")

        def scan(code):
            page.locator("#isbn-input").fill(code)
            page.get_by_test_id("check-button").click()

        scan("9782253083733")
        selected = page.locator("#verify-volumes [aria-current]")
        expect(page.locator("#verdict-label")).to_have_text("À acheter")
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
        assert_page_clean(page)
    finally:
        ctx.close()


def wait_for_copy(page):
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if page.evaluate("""() => Object.keys(localStorage).some(k =>
            k.startsWith('shelf-store-data:') && JSON.parse(localStorage[k]).verify)"""):
            return
        page.wait_for_timeout(100)
    raise AssertionError("home page did not save verification data")


def test_refresh_and_logout(live_server, browser, setup_admin):
    ctx = browser.new_context()
    try:
        requests = []
        ctx.on("request", lambda r: requests.append(r.url) if "/api/store/data?" in r.url else None)
        page = _login(live_server, ctx, setup_admin)
        wait_for_copy(page)
        _wait_for_sw_control(page)
        page.reload()
        assert len(requests) == 1
        page.evaluate("""() => {
            const key = Object.keys(localStorage).find(k => k.startsWith('shelf-verify-sync:'));
            localStorage[key] = '1';
        }""")
        ctx.set_offline(True)
        with page.expect_response("**/api/store/data?check=1"):
            ctx.set_offline(False)
        assert len(requests) == 2
        page.get_by_test_id("account-menu-button").click()
        page.get_by_test_id("account-menu-logout").click()
        page.wait_for_url("**/login*")
        assert not page.evaluate("Object.keys(localStorage).some(k => k.startsWith('shelf-store-data:'))")
        assert_page_clean(page)
    finally:
        ctx.close()
