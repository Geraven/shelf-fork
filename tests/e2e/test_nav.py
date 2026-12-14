"""E2E tests: nav tabs — visibility rules, responsive layout, back links.

`nav_page` (and its baseline reset) lives in conftest.py.
`live_server` is session-scoped and shared with the rest of the e2e suite,
and nav settings are cached in the server process. Every test that touches
a nav-relevant setting goes through `nav_page`, which resets the baseline
(nothing hidden, no vision provider, no Hardcover token) both before and
after the test so state never leaks into other files.
"""
import re

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import (
    _csrf_headers,
    assert_page_clean,
    insert_item,
)

from tests.e2e.test_responsive import _MEASURE

pytestmark = pytest.mark.e2e

def test_unconfigured_instance_hides_intake_and_discover(live_server, nav_page):
    nav_page.goto(f"{live_server['url']}/browse")
    nav_page.wait_for_load_state("networkidle")

    # Open the shared Tools disclosure.
    nav_page.get_by_test_id("library-tools-button").click()
    for key in ("browse", "store", "stats"):
        expect(nav_page.locator(f'[data-nav-tab="{key}"]')).to_be_visible()
    for key in ("intake", "discover"):
        expect(nav_page.locator(f'[data-nav-tab="{key}"]')).to_have_count(0)
    expect(nav_page.get_by_test_id("library-main-nav").locator('[data-nav-tab="series"]')).to_be_visible()
    expect(nav_page.get_by_test_id("library-tools-panel").locator('[data-nav-tab="series"]')).to_have_count(0)


def test_hardcover_token_shows_discover_without_restart(live_server, nav_page):
    resp = nav_page.request.post(
        f"{live_server['url']}/api/settings",
        form={"hardcover_token": "test-hc-token-e2e"},
        headers=_csrf_headers(nav_page),
    )
    assert resp.status in (200, 303)

    nav_page.goto(f"{live_server['url']}/browse")
    nav_page.wait_for_load_state("networkidle")
    nav_page.get_by_test_id("library-tools-button").click()
    expect(nav_page.locator('[data-nav-tab="discover"]')).to_be_visible()


# ---------------------------------------------------------------------------
# (c) / (d) — hidden tabs still serve; Navigation card round-trips
# ---------------------------------------------------------------------------


def test_hidden_tab_route_still_serves(live_server, nav_page):
    """Visibility is presentation only — hiding Stats from the nav must not
    stop /stats from serving."""
    base = live_server["url"]
    nav_page.goto(f"{base}/settings")
    nav_page.wait_for_load_state("networkidle")
    form = nav_page.locator('form[action="/api/settings/nav"]')
    form.locator("input[name=stats]").uncheck()
    with nav_page.expect_navigation():
        form.locator('button[type=submit]').click()

    nav_page.goto(f"{base}/browse")
    nav_page.wait_for_load_state("networkidle")
    expect(nav_page.locator('[data-nav-tab="stats"]')).to_have_count(0)

    resp = nav_page.goto(f"{base}/stats")
    assert resp.status == 200
    expect(nav_page.locator("h1")).to_contain_text(re.compile("stat", re.I))


def test_navigation_card_round_trips(live_server, nav_page):
    base = live_server["url"]
    nav_page.goto(f"{base}/settings")
    nav_page.wait_for_load_state("networkidle")

    form = nav_page.locator('form[action="/api/settings/nav"]')
    journal_cb = form.locator("input[name=journal]")
    expect(journal_cb).to_be_checked()

    journal_cb.uncheck()
    with nav_page.expect_navigation():
        form.locator('button[type=submit]').click()

    nav_page.goto(f"{base}/browse")
    nav_page.wait_for_load_state("networkidle")
    expect(nav_page.locator('[data-nav-tab="journal"]')).to_have_count(0)

    # Checkbox reflects the persisted state on a fresh render...
    nav_page.goto(f"{base}/settings")
    nav_page.wait_for_load_state("networkidle")
    form = nav_page.locator('form[action="/api/settings/nav"]')
    expect(form.locator("input[name=journal]")).not_to_be_checked()

    # ...and re-checking it restores the tab.
    form.locator("input[name=journal]").check()
    with nav_page.expect_navigation():
        form.locator('button[type=submit]').click()

    nav_page.goto(f"{base}/browse")
    nav_page.wait_for_load_state("networkidle")
    nav_page.get_by_test_id("library-tools-button").click()
    expect(nav_page.locator('[data-nav-tab="journal"]')).to_be_visible()


def test_configure_jumps_to_the_integrations_tab(live_server, nav_page):
    """The Configure link beside an auto-hidden tab must actually switch tabs.

    This is the only gate on the button's `setTab('integrations')` target:
    `make check-alpine` validates expression syntax but never resolves method
    names or tab values, so a typo would ship silently past every other check.
    `nav_page`'s baseline has no Hardcover token, which is what renders the
    Discover row's hint in the first place.
    """
    base = live_server["url"]
    nav_page.goto(f"{base}/settings")
    nav_page.wait_for_load_state("networkidle")
    # setTab persists to localStorage and the browser context is shared across
    # the session, so pick the starting tab rather than inheriting one.
    nav_page.locator('[data-testid="tab-library"]').click()

    nav_form = nav_page.locator('form[action="/api/settings/nav"]')
    expect(nav_form).to_be_visible()

    nav_page.locator('[data-testid="configure-discover"]').click()

    expect(nav_page.locator("#hardcover_token")).to_be_visible()
    expect(nav_form).to_be_hidden()

    # Leave the shared context on the tab the other tests expect.
    nav_page.locator('[data-testid="tab-library"]').click()


# ---------------------------------------------------------------------------
# (e) — responsive layout and return paths
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("width", (320, 390, 690, 691, 1024, 1440))
def test_library_navigation_and_tools_fit_the_viewport(live_server, nav_page, width):
    base = live_server["url"]
    nav_page.set_viewport_size({"width": width, "height": 844})
    nav_page.goto(f"{base}/browse")
    navigation = nav_page.get_by_test_id("library-main-nav")
    expect(navigation.get_by_role("link", name="Novels")).to_be_visible()
    nav_page.get_by_test_id("library-tools-button").click()
    panel = nav_page.get_by_test_id("library-tools-panel")
    expect(panel).to_be_visible()
    expect(panel.locator('[data-nav-tab="browse"]')).to_have_attribute("aria-current", "page")
    box = panel.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= width
    geometry = nav_page.evaluate(_MEASURE)
    assert geometry["scrollWidth"] <= geometry["clientWidth"] + 1, geometry
    panel.locator('[data-nav-tab="stats"]').click()
    nav_page.wait_for_url(f"{base}/stats")
    navigation.get_by_role("link", name="Recently added").click()
    nav_page.wait_for_url(f"{base}/")
    assert_page_clean(nav_page)


# ---------------------------------------------------------------------------
# (f) — item-detail back links
# ---------------------------------------------------------------------------


def test_back_link_from_series(live_server, nav_page):
    item_id = insert_item(
        live_server["data_dir"], title="Nav Series Probe", series_name="Nav Probe Series", series_position=1
    )
    nav_page.goto(f"{live_server['url']}/series")
    nav_page.wait_for_load_state("networkidle")
    nav_page.locator('a[title="Nav Series Probe"]').click()
    nav_page.wait_for_url(re.compile(rf"/item/{item_id}\?from=series"))

    back_link = nav_page.get_by_role("link", name=re.compile("Back to series"))
    expect(back_link).to_be_visible()
    back_link.click()
    nav_page.wait_for_url(f"{live_server['url']}/series")


def test_back_link_from_stats(live_server, nav_page):
    item_id = insert_item(live_server["data_dir"], title="Nav Stats Probe")
    nav_page.goto(f"{live_server['url']}/stats")
    nav_page.wait_for_load_state("networkidle")
    nav_page.locator(f'a[href="/item/{item_id}?from=stats"]').click()
    nav_page.wait_for_url(re.compile(rf"/item/{item_id}\?from=stats"))

    back_link = nav_page.get_by_role("link", name=re.compile("Back to stats"))
    expect(back_link).to_be_visible()
    back_link.click()
    nav_page.wait_for_url(f"{live_server['url']}/stats")


def test_back_link_defaults_to_browse(live_server, nav_page):
    item_id = insert_item(live_server["data_dir"], title="Nav Deep Link Probe")
    nav_page.goto(f"{live_server['url']}/item/{item_id}")
    nav_page.wait_for_load_state("networkidle")

    back_link = nav_page.get_by_role("link", name=re.compile("Back to collection"))
    expect(back_link).to_be_visible()
    back_link.click()
    nav_page.wait_for_url(f"{live_server['url']}/browse")


def test_edit_round_trip_preserves_origin(live_server, nav_page):
    item_id = insert_item(
        live_server["data_dir"], title="Nav Edit Roundtrip Probe",
        series_name="Nav Roundtrip Series", series_position=1,
    )
    base = live_server["url"]
    nav_page.goto(f"{base}/item/{item_id}?from=series")
    nav_page.wait_for_load_state("networkidle")

    nav_page.get_by_role("link", name="Edit").click()
    nav_page.wait_for_url(re.compile(rf"/item/{item_id}/edit\?from=series"))
    # The origin survives as a hidden field, not just the URL.
    expect(nav_page.locator('input[name=from]')).to_have_value("series")

    nav_page.locator('[data-testid="save-btn"]').click()
    nav_page.wait_for_url(re.compile(rf"/item/{item_id}\?from=series"))

    back_link = nav_page.get_by_role("link", name=re.compile("Back to series"))
    expect(back_link).to_be_visible()
