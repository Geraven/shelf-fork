"""Shelf served under a URL sub-path, behind a prefix-stripping proxy (#165).

The server runs as `tests.e2e.prefix_app:app` with SHELF_BASE_PATH set: the
wrapper strips /ingress/test like Home Assistant ingress does, and records
every request the browser makes outside the prefix and every in-prefix 404.
The contract: after each walk, both lists are empty.
"""
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import (
    ADMIN_PASSWORD, ADMIN_USERNAME, _boot_server, _run_setup_wizard,
    assert_page_clean, attach_page_guard, insert_item, insert_read,
)

pytestmark = pytest.mark.e2e

PREFIX = "/ingress/test"


@pytest.fixture(scope="module")
def prefixed(upc_stub, browser):
    with _boot_server(
        {"SHELF_BASE_PATH": PREFIX},
        clear_env=("SHELF_I18N",),
        upc_stub_url=upc_stub["url"],
        target="tests.e2e.prefix_app:app", mount=PREFIX,
    ) as server:
        # The setup wizard is a walk too: observe it before any per-test reset
        # erases what it requested (diff review codex M2).
        _report(server, reset=True)
        _run_setup_wizard(browser, server["url"])
        assert _report(server) == {"escaped": [], "not_found": []}
        yield server


def _report(server, reset=False):
    method = "DELETE" if reset else "GET"
    return httpx.request(method, f"{server['origin']}/__report").json()


@pytest.fixture
def server(prefixed):
    _report(prefixed, reset=True)
    yield prefixed
    # The contract every walk below shares: nothing left the prefix, nothing 404'd.
    assert _report(prefixed) == {"escaped": [], "not_found": []}


def _login(ctx, server):
    pg = attach_page_guard(ctx.new_page())
    pg.goto(f"{server['url']}/login")
    pg.fill("input[name=username]", ADMIN_USERNAME)
    pg.fill("input[name=password]", ADMIN_PASSWORD)
    pg.click("button[type=submit]")
    # G84: wait for "not the login page", not for a fixed landing page.
    pg.wait_for_url(lambda u: "/login" not in u, timeout=10_000)
    assert pg.url.startswith(server["url"] + "/")
    return pg


def test_login_scopes_cookies_and_logout_clears_both_paths(server, browser):
    ctx = browser.new_context()
    pg = _login(ctx, server)
    paths = {c["name"]: c["path"] for c in ctx.cookies()}
    assert paths == {"access_token": PREFIX, "csrf_token": PREFIX}
    # A pair left at / by the same host serving Shelf at the root before.
    ctx.add_cookies([
        {"name": "access_token", "value": "legacy", "domain": "127.0.0.1", "path": "/"},
        {"name": "csrf_token", "value": "legacy", "domain": "127.0.0.1", "path": "/"},
    ])
    pg.evaluate("() => document.querySelector('form[action$=\"/logout\"]').submit()")
    pg.wait_for_url(lambda u: "/login" in u, timeout=10_000)
    assert pg.url == f"{server['url']}/login"
    assert [c for c in ctx.cookies() if c["name"] == "access_token"] == []
    assert_page_clean(pg)
    ctx.close()


def test_redirect_and_refresh_headers(server):
    resp = httpx.get(f"{server['url']}/browse", follow_redirects=False)
    assert resp.status_code == 303
    assert resp.headers["location"] == f"{PREFIX}/login"
    resp = httpx.get(f"{server['url']}/browse?q=a", follow_redirects=False,
                     headers={"Sec-Fetch-Mode": "navigate", "Sec-Fetch-Site": "cross-site"})
    assert resp.headers["refresh"] == f"0;url={PREFIX}/browse?q=a"


def test_home_search_keeps_the_selected_book_category_and_series_scope(server, browser):
    insert_item(server["data_dir"], title="Space Hero", media_type="comic", isbn="9789020009095")
    insert_item(server["data_dir"], title="Space Novel", media_type="book", isbn="9789020009101")
    ctx = browser.new_context(locale="fr-BE", viewport={"width": 390, "height": 844})
    try:
        page = _login(ctx, server)
        page.get_by_role("navigation", name="Type de livre").get_by_role("link", name="Comics", exact=True).click()
        page.get_by_role("link", name="Titres indépendants", exact=True).click()
        expect(page.get_by_test_id("catalogue-results")).to_contain_text("Space Hero")
        expect(page.get_by_test_id("catalogue-results")).not_to_contain_text("Space Novel")
        page.get_by_role("link", name="Titres", exact=True).click()
        field = page.get_by_role("searchbox", name="Rechercher dans le catalogue")
        field.fill("Space")
        field.press("Enter")
        results = page.get_by_test_id("catalogue-results")
        expect(results).to_have_attribute("data-layout", "titles")
        expect(results).to_contain_text("Space Hero")
        expect(results).not_to_contain_text("Space Novel")
        assert "series_scope=standalone" in page.url
        sidebar = page.get_by_test_id("library-main-nav")
        expect(sidebar.get_by_role("link")).to_have_count(8)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.set_viewport_size({"width": 1440, "height": 940})
        expect(sidebar.get_by_role("link", name="À acheter")).to_be_visible()
        assert sidebar.bounding_box()["x"] < results.bounding_box()["x"]
        assert_page_clean(page)
    finally:
        ctx.close()


@pytest.mark.parametrize("width", (320, 390))
def test_mobile_library_tabs_stay_in_one_row_under_ingress(server, browser, width):
    ctx = browser.new_context(locale="fr-BE", viewport={"width": width, "height": 844})
    try:
        page = _login(ctx, server)
        nav = page.get_by_test_id("library-main-nav")
        links = nav.get_by_role("link")
        expect(links).to_have_count(8)
        sizes = [link.bounding_box() for link in links.all()]
        assert {box["y"] for box in sizes} == {sizes[0]["y"]}
        assert all(box["height"] >= 44 and box["width"] >= 44 for box in sizes)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        expect(nav.get_by_text("Récents", exact=True)).to_be_visible()
        assert nav.evaluate("(el) => el.scrollWidth > el.clientWidth")

        last = nav.get_by_role("link", name="À acheter")
        last.focus()
        page.keyboard.press("Enter")
        page.wait_for_url(server["url"] + "/to-buy")
        expect(last).to_have_attribute("aria-current", "page")
        tab, strip = last.bounding_box(), nav.bounding_box()
        assert tab["x"] >= strip["x"] - 1
        assert tab["x"] + tab["width"] <= strip["x"] + strip["width"] + 1
        expect(last).to_have_css("background-color", "rgba(0, 0, 0, 0)")
        assert_page_clean(page)
    finally:
        ctx.close()


@pytest.mark.parametrize("width", (390, 1440))
def test_tools_and_administration_share_library_navigation_under_ingress(server, browser, width):
    ctx = browser.new_context(locale="fr-BE", viewport={"width": width, "height": 844})
    try:
        page = _login(ctx, server)
        home = server["url"] + "/"
        palette = page.locator(".library-shell").evaluate(
            "(el) => getComputedStyle(el).backgroundColor"
        )
        tools = page.get_by_test_id("library-tools-button")
        links = page.get_by_test_id("library-tools-panel")
        nav = page.get_by_test_id("library-main-nav")
        for key, path in (
            ("browse", "/browse"),
            ("journal", "/journal"), ("stats", "/stats"), ("shelf-fill", "/shelf-fill"),
        ):
            tools.click()
            expect(links.locator('[data-nav-tab="series"]')).to_have_count(0)
            links.locator(f'[data-nav-tab="{key}"]').click()
            page.wait_for_url(server["url"] + path)
            expect(nav).to_be_visible()
            expect(page.locator("main h1.library-heading")).to_be_visible()
            assert page.locator(".library-shell").evaluate(
                "(el) => getComputedStyle(el).backgroundColor"
            ) == palette
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        for key, path in (
            ("profile", "/account"), ("libraries", "/libraries"),
            ("sharing", "/library/sharing"), ("settings", "/settings"),
        ):
            page.get_by_test_id("account-menu-button").click()
            page.get_by_test_id(f"account-menu-{key}").click()
            page.wait_for_url(server["url"] + path)
            expect(nav).to_be_visible()
            expect(page.locator("main h1.library-heading")).to_be_visible()
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

        tools.click()
        links.locator('[data-nav-tab="store"]').click()
        page.wait_for_url(server["url"] + "/store")
        page.get_by_role("link", name="Bibliothèque").click()
        page.wait_for_url(home)
        page.get_by_test_id("library-tools-button").click()
        links.locator('[data-nav-tab="browse"]').click()
        page.locator(".library-brand").click()
        page.wait_for_url(home)
        assert_page_clean(page)
    finally:
        ctx.close()


def test_account_menu_shortcut_help_under_the_prefix(server, browser):
    ctx = browser.new_context(locale="en-US")
    try:
        pg = _login(ctx, server)
        pg.goto(f"{server['url']}/browse")
        opener = pg.get_by_test_id("account-menu-button")
        opener.click()
        pg.get_by_test_id("account-menu-shortcuts").click()
        expect(pg.locator("#shortcut-modal")).to_be_visible()
        expect(pg.get_by_test_id("account-menu-panel")).to_be_hidden()
        pg.keyboard.press("Escape")
        expect(pg.locator("#shortcut-modal")).to_be_hidden()
        expect(opener).to_be_focused()
        assert_page_clean(pg)
    finally:
        ctx.close()


def test_translated_interface_is_on_under_the_prefix(server):
    """The fixture clears SHELF_I18N, so a shell exporting `off` cannot hide
    the Language picker from this walk (diff review codex M1)."""
    resp = httpx.get(f"{server['url']}/login", headers={"Accept-Language": "it"})
    assert '<html lang="it"' in resp.text


def test_french_theme_picker_persists_under_the_prefix(server, browser):
    ctx = browser.new_context(locale="fr-BE", color_scheme="dark", viewport={"width": 390, "height": 844})
    try:
        pg = _login(ctx, server)
        pg.get_by_test_id("account-menu-button").click()
        pg.get_by_test_id("account-menu-profile").click()
        root = pg.locator("html")
        picker = pg.get_by_test_id("account-theme")
        expect(root).to_have_attribute("lang", "fr")
        expect(pg.get_by_role("heading", name="Apparence")).to_be_visible()
        expect(pg.get_by_label("Thème")).to_have_value("light")
        expect(pg.locator("body")).to_have_css("background-color", "rgb(244, 246, 249)")
        expect(pg.get_by_test_id("account-language").locator("option[value=fr]")).to_have_text("Français")

        picker.select_option("dark")
        expect(pg.locator("body")).to_have_css("background-color", "rgb(15, 17, 23)")
        pg.reload()
        expect(picker).to_have_value("dark")
        expect(root).to_have_attribute("data-shelf-theme", "dark")

        picker.select_option("system")
        expect(root).to_have_attribute("data-shelf-theme", "dark")
        pg.emulate_media(color_scheme="light")
        expect(root).to_have_attribute("data-shelf-theme", "light")
        pg.reload()
        expect(picker).to_have_value("system")
        expect(root).to_have_attribute("data-shelf-theme", "light")
        assert_page_clean(pg)
    finally:
        ctx.close()


def test_trailing_slash_stays_inside_the_prefix(server, browser):
    """Starlette's slash redirect is absolute and prefix-free (diff review F4)."""
    ctx = browser.new_context()
    pg = _login(ctx, server)
    pg.goto(f"{server['url']}/browse/")
    assert pg.url == f"{server['url']}/browse"
    assert_page_clean(pg)
    ctx.close()


def test_browse_filter_and_second_page(server, browser):
    for i in range(65):
        insert_item(server["data_dir"], title=f"Prefix Book {i:02d}", isbn=f"97800000{i:05d}")
    ctx = browser.new_context()
    pg = _login(ctx, server)
    # The prefixed server is shared with the other Ingress tests.
    pg.goto(f"{server['url']}/browse?q=Prefix+Book")
    cards = pg.locator("#item-grid [data-item-id]")
    expect(cards).to_have_count(60, timeout=10_000)

    def second_page(response):
        url = urlsplit(response.url)
        return url.path == f"{PREFIX}/api/search" and parse_qs(url.query).get("page") == ["2"]

    with pg.expect_response(second_page) as next_page:
        pg.locator("#load-more").scroll_into_view_if_needed()
    assert next_page.value.ok
    expect(cards).to_have_count(65, timeout=10_000)
    expect(pg.locator("#load-more")).to_have_count(0)
    search = pg.locator("input[name=q]:visible").first
    search.fill("Prefix Book 07")
    with pg.expect_response(lambda r: f"{PREFIX}/api/search" in r.url):
        search.press("Enter")
    expect(cards).to_have_count(1, timeout=10_000)
    assert PREFIX + "/browse" in pg.url
    assert_page_clean(pg)
    ctx.close()


def _seed_cover(data_dir, item):
    """A real image on disk, so the page requests and decodes a cover (F5).

    The app's own PNG icon, not one drawn here: Pillow is not a project
    dependency, and CI has none (the browser sniffs the bytes, not the name).
    """
    import sqlite3
    from tests.e2e.conftest import APP_DIR
    image = (APP_DIR / "static" / "icons" / "icon-192.png").read_bytes()
    (data_dir / "covers").mkdir(exist_ok=True)
    (data_dir / "covers" / f"{item}.jpg").write_bytes(image)
    conn = sqlite3.connect(str(data_dir / "shelf.db"))
    try:
        conn.execute("UPDATE items SET cover_path = ? WHERE id = ?", (f"covers/{item}.jpg", item))
        conn.commit()
    finally:
        conn.close()


def test_item_detail_edit_and_save(server, browser):
    item = insert_item(server["data_dir"], title="Edit Me Under A Prefix", isbn="9780000099999")
    _seed_cover(server["data_dir"], item)
    ctx = browser.new_context()
    pg = _login(ctx, server)
    pg.goto(f"{server['url']}/item/{item}")
    cover = pg.locator(f'img[src*="/covers/{item}.jpg"]').first
    expect(cover).to_be_visible(timeout=10_000)
    assert cover.get_attribute("src").startswith(f"{PREFIX}/covers/")
    # G21: evaluate, not wait_for_function — decode() settles once the bytes arrive.
    assert cover.evaluate("(img) => img.decode().then(() => img.naturalWidth)") > 0
    pg.click(f'a[href="{PREFIX}/item/{item}/edit"]')
    pg.wait_for_url(f"{server['url']}/item/{item}/edit")
    pg.fill("input[name=title]", "Edited Under A Prefix")
    pg.locator("form[action$='/api/items/%d'] button[type=submit]" % item).first.click()
    pg.wait_for_url(lambda u: u.rstrip("/").endswith(f"/item/{item}"), timeout=10_000)
    expect(pg.locator("h1")).to_contain_text("Edited Under A Prefix")
    assert_page_clean(pg)
    ctx.close()


def test_scan_reaches_the_scan_route(server, browser):
    ctx = browser.new_context()
    pg = _login(ctx, server)
    pg.goto(f"{server['url']}/scan")
    pg.fill("#isbn-input", "999999999999")
    pg.press("#isbn-input", "Enter")
    expect(pg.locator(".scan-result").first).to_contain_text("not found", timeout=20_000)
    assert_page_clean(pg)
    ctx.close()


def test_settings_event_stream(server, browser):
    ctx = browser.new_context()
    pg = _login(ctx, server)
    pg.goto(f"{server['url']}/settings")
    # Drive the app's own EventSource, not one the test builds (diff review F5).
    # An unsaved key enables the button; the stream reads the saved key, finds
    # none, and answers one error frame without calling ISBNdb.
    key = pg.locator('input[x-model="apiKey"]')
    key.evaluate("(el) => { el.value = 'unsaved'; el.dispatchEvent(new Event('input')); }")
    with pg.expect_request(lambda r: "/api/valuate/stream" in r.url) as req:
        pg.locator('[data-testid="valuation-run"]').dispatch_event("click")
    assert req.value.url == f"{server['url']}/api/valuate/stream"
    assert_page_clean(pg)
    ctx.close()


@pytest.mark.parametrize("name", ["access_token", "csrf_token"])
def test_foreign_root_cookie_does_not_shadow_the_session(server, browser, name):
    """Another app on the host left a same-name cookie at Path=/ (diff review F1).

    The browser sends the scoped cookie first; the server must read that one.
    """
    ctx = browser.new_context()
    ctx.add_cookies([{"name": name, "value": "another-app", "domain": "127.0.0.1", "path": "/"}])
    pg = _login(ctx, server)
    assert pg.url.startswith(server["url"] + "/") and "/login" not in pg.url
    status = pg.evaluate("""async () => (await fetch(shelfUrl('/api/settings/trash'), {method: 'POST',
        headers: {'X-CSRF-Token': window.csrfToken()}})).status""")
    assert status == 200
    assert_page_clean(pg)
    ctx.close()


def test_share_link_copy_and_open(server, browser):
    ctx = browser.new_context(permissions=["clipboard-read", "clipboard-write"])
    pg = _login(ctx, server)
    created = pg.evaluate("""async () => {
        const r = await fetch(shelfUrl('/api/share'), {method: 'POST',
            headers: {'X-CSRF-Token': window.csrfToken()}, body: new URLSearchParams({scope: 'wishlist'})});
        return r.ok;
    }""")
    assert created
    pg.goto(f"{server['url']}/settings")
    button = pg.locator("button[data-token]").first
    token = button.get_attribute("data-token")
    button.dispatch_event("click")
    pg.wait_for_timeout(300)
    copied = pg.evaluate("() => navigator.clipboard.readText()")
    assert copied == f"{server['origin']}{PREFIX}/share/{token}"
    anon = browser.new_context()
    sp = attach_page_guard(anon.new_page())
    sp.goto(copied)
    expect(sp.locator("body")).to_be_visible()
    css = sp.evaluate("() => [...document.styleSheets].map(s => s.href)")
    assert f"{server['url']}/static/css/app.css" in css[0]
    assert_page_clean(sp)
    anon.close()
    assert_page_clean(pg)
    ctx.close()


def test_store_mode_offline_and_foreign_cache_survives(server, browser):
    insert_item(server["data_dir"], title="Offline Probe", isbn="9780000088888")  # G156
    ctx = browser.new_context()
    pg = _login(ctx, server)
    pg.evaluate("() => caches.open('other-app').then(c => c.put('/x', new Response('keep')))")
    pg.goto(f"{server['url']}/store")
    # Bounded: a worker whose install fails never becomes ready, and an
    # unbounded wait turns that red into a hang.
    scope = pg.evaluate("""() => Promise.race([
        navigator.serviceWorker.ready.then(r => r.scope),
        new Promise(resolve => setTimeout(() => resolve('not ready'), 10000)),
    ])""")
    assert scope == f"{server['url']}/"
    for _ in range(50):
        if pg.evaluate("() => !!navigator.serviceWorker.controller"):
            break
        pg.reload()
        pg.wait_for_timeout(200)
    assert pg.evaluate("() => !!navigator.serviceWorker.controller")
    names = pg.evaluate("() => caches.keys()")
    assert "other-app" in names
    assert any(n.startswith("shelf-store-") for n in names)
    ctx.set_offline(True)
    pg.reload()
    status = pg.get_by_test_id("status-line")
    expect(status).to_contain_text("titles cached", timeout=10_000)
    expect(status).to_contain_text("offline")
    ctx.set_offline(False)
    with pg.expect_response(lambda r: r.url == f"{server['url']}/api/store/data" and r.ok):
        pg.reload()
    expect(status).to_contain_text("online")
    expect(status).to_contain_text("titles cached")
    assert pg.evaluate("() => caches.has('other-app')")
    assert_page_clean(pg)
    ctx.close()


def test_wrapup_fonts_and_komga_action(server, browser):
    ctx = browser.new_context()
    pg = _login(ctx, server)
    item = insert_item(server["data_dir"], title="Finished Under A Prefix", isbn="9780000077777")
    requests = []
    pg.on("request", lambda r: requests.append(r.url))
    pg.goto(f"{server['url']}/item/{item}")
    assert pg.locator('script[src$="/static/js/komga-item.js"]').count() == 1
    with pg.expect_response(lambda r: f"{PREFIX}/api/komga/items/{item}/action" in r.url) as resp:
        pg.reload()
    assert resp.value.status == 200
    insert_read(server["data_dir"], item)
    pg.goto(f"{server['url']}/stats/wrapup?period=2026")
    # wrapup.js loads two fonts by shelfUrl before drawing; the canvas records
    # which stack it drew in, so a font URL that left the prefix reads "fallback".
    expect(pg.locator("canvas[data-font]")).to_have_attribute("data-font", "inter", timeout=10_000)
    assert_page_clean(pg)
    ctx.close()


def test_series_navigation_keeps_the_rayon_and_hub_filters_under_ingress(server, browser):
    item_id = insert_item(server["data_dir"], isbn="9789020009477", title="Ingress Atlas One",
                          media_type="comic", series_name="Ingress Atlas", series_position=1)
    with browser.new_context(locale="en-US", viewport={"width": 390, "height": 844}) as ctx:
        page = _login(ctx, server)
        reference = {
            "ok": True, "source": "bnf", "total": 1, "missing": 0, "wishlisted": 0,
            "books": [{"title": "Ingress Atlas One", "status": "owned", "number": "1",
                       "series_position": 1, "local_item_id": item_id}],
        }
        page.route("**/api/series/check?*", lambda route: route.fulfill(json=reference))
        nav = page.get_by_test_id("library-main-nav")
        nav.locator('[data-nav-tab="catalogue"]').click()
        expect(page.get_by_test_id("catalogue-results")).to_contain_text("Ingress Atlas")
        nav.get_by_role("link", name="Comic books").click()
        page.get_by_role("link", name="Series", exact=True).last.click()
        page.get_by_role("link", name="List", exact=True).click()
        catalogue_url = page.url
        page.get_by_test_id("catalogue-results").get_by_role("link", name="Ingress Atlas").click()
        series_url = page.url
        page.get_by_test_id("series-volume-sequence").get_by_role("button", name="Ingress Atlas One").click()
        page.wait_for_url(f"**/item/{item_id}?*")
        expect(page.get_by_test_id("item-back")).to_have_text("← Ingress Atlas")
        page.get_by_test_id("item-back").click()
        page.wait_for_url(series_url)
        page.get_by_test_id("series-back").click()
        expected_catalogue = urlsplit(catalogue_url)
        page.wait_for_url(lambda url: urlsplit(url).path == expected_catalogue.path
                          and parse_qs(urlsplit(url).query) == parse_qs(expected_catalogue.query))

        nav.locator('[data-nav-tab="series"]').click()
        page.locator(".library-series-groups").get_by_role("link", name="Comic books").click()
        page.get_by_test_id("filter-incomplete").click()
        page.locator('a[title="Ingress Atlas One"]').click()
        expect(page.get_by_test_id("item-back")).to_have_text("← Back to series")
        page.get_by_test_id("item-back").click()
        expected = {"book_group": ["comics"], "completion": ["incomplete"]}
        assert parse_qs(urlsplit(page.url).query) == expected
        expect(page.get_by_test_id("filter-incomplete")).to_have_attribute("aria-pressed", "true")
        assert_page_clean(page)


def test_series_context_survives_cover_upload_and_reading_status_under_ingress(server, browser):
    item_id = insert_item(server["data_dir"], isbn="9789020009514", title="Le Faucon éternel",
                          authors="David Gemmell", series_name="La Reine Faucon",
                          series_position=2, owned=1)
    with browser.new_context(locale="en-US", viewport={"width": 390, "height": 844}) as ctx:
        page = _login(ctx, server)
        api = f"{PREFIX}/api/items/{item_id}"
        # Isolate the external cover search. The upload, redirect and status
        # change all run against the real application.
        page.route("**/cover-search", lambda route: route.fulfill(
            content_type="text/html",
            body=(f'<form hx-post="{api}/cover-upload" hx-swap="none" enctype="multipart/form-data">'
                  '<input type="file" name="cover"><button type="submit">Upload cover</button></form>'),
        ))
        filters = {"book_group":["books"], "series_scope":["series"], "layout":["list"],
                   "order":["authors"], "direction":["desc"], "q":["Faucon"]}
        page.goto(server["url"] + "/catalogue?book_group=books&series_scope=series&layout=list"
                  "&order=authors&direction=desc&q=Faucon")
        page.get_by_test_id("catalogue-results").get_by_role("link", name="La Reine Faucon").click()
        series_url = page.url
        page.get_by_test_id("series-volume-sequence").get_by_role("button", name="Le Faucon éternel").click()
        item_url = page.url

        page.get_by_role("button", name="Find cover").click()
        page.locator("#cover-candidates input[type=file]").set_input_files({
            "name": "cover.jpg", "mimeType": "image/jpeg", "buffer": b"\xff\xd8\xff\xe0" + b"0" * 200,
        })
        with page.expect_navigation():
            page.get_by_role("button", name="Upload cover").click()
        assert page.url == item_url
        expect(page.locator(f'img[src$="/covers/{item_id}.jpg"]')).to_be_visible()

        with page.expect_response(lambda response: response.url.endswith(f"{api}/reading-status")) as response:
            page.locator('#reading-status-section button[hx-vals*="reading"]').click()
        assert response.value.ok
        assert page.url == item_url
        expect(page.get_by_test_id("item-back")).to_have_attribute("href", urlsplit(series_url).path + "?" + urlsplit(series_url).query)

        page.get_by_role("link", name="La Reine Faucon", exact=True).click()
        page.wait_for_url(series_url)
        page.get_by_test_id("series-back").click()
        assert urlsplit(page.url).path == f"{PREFIX}/catalogue"
        assert parse_qs(urlsplit(page.url).query) == filters
        assert_page_clean(page)


def test_advanced_catalogue_item_returns_to_the_filtered_list(server, browser):
    title = "Harbour Navigation Probe"
    item = insert_item(server["data_dir"], isbn="9789020009545", title=title, media_type="book")
    with browser.new_context(locale="en-US", viewport={"width": 390, "height": 844}) as ctx:
        page = _login(ctx, server)
        page.goto(f'{server["url"]}/browse?q=Harbour&media_type_filter=book&sort=title_asc&view=list')
        row = page.locator(f'tr[data-item-id="{item}"]')
        expect(row).to_be_visible()
        with page.expect_navigation():
            row.get_by_role("link", name=title).press("Enter")
        item_path = urlsplit(page.url)
        assert item_path.path == f"{PREFIX}/item/{item}"
        assert parse_qs(item_path.query)["view"] == ["list"]
        page.get_by_test_id("item-back").click()
        expect(row).to_be_visible()
        target = urlsplit(page.url)
        assert target.path == f"{PREFIX}/browse"
        assert parse_qs(target.query) == {
            "q": ["Harbour"], "media_type_filter": ["book"], "sort": ["title_asc"], "view": ["list"],
        }
        assert_page_clean(page)
