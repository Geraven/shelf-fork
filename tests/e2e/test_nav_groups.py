"""Keyboard behavior of the shared Tools and Account disclosures."""

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import assert_page_clean

pytestmark = pytest.mark.e2e


@pytest.mark.parametrize("destination", ("/", "/browse", "/settings"))
def test_tools_closes_on_escape_outside_click_and_account(destination, live_server, nav_page):
    page = nav_page
    page.goto(live_server["url"] + destination)
    button = page.get_by_test_id("library-tools-button")
    panel = page.get_by_test_id("library-tools-panel")
    expect(panel).to_be_hidden()

    button.focus()
    page.keyboard.press("Enter")
    expect(panel).to_be_visible()
    page.keyboard.press("Tab")
    expect(panel.locator('[data-nav-tab="catalogue"]')).to_be_focused()
    page.keyboard.press("Escape")
    expect(panel).to_be_hidden()
    expect(button).to_be_focused()

    button.click()
    page.locator("main h1").click()
    expect(panel).to_be_hidden()

    button.click()
    page.get_by_test_id("account-menu-button").click()
    expect(panel).to_be_hidden()
    expect(page.get_by_test_id("account-menu-panel")).to_be_visible()
    page.keyboard.press("Escape")
    assert_page_clean(page)


def test_tabbing_past_the_tools_closes_the_menu(live_server, nav_page):
    nav_page.goto(live_server["url"] + "/browse")
    button = nav_page.get_by_test_id("library-tools-button")
    panel = nav_page.get_by_test_id("library-tools-panel")
    button.focus()
    nav_page.keyboard.press("Enter")
    expect(panel).to_be_visible()
    for _ in range(panel.get_by_role("link").count() + 1):
        nav_page.keyboard.press("Tab")
    expect(panel).to_be_hidden()
    expect(nav_page.locator("#page-launcher-trigger")).to_be_focused()
    assert_page_clean(nav_page)
