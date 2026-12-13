"""Camera callbacks, persistence and batch resolution through the Scan page."""

import pytest
from playwright.sync_api import expect

from tests.e2e.conftest import insert_item

pytestmark = pytest.mark.e2e


def test_camera_queues_isbns_and_can_process_them_after_reload(live_server, authed_page):
    pg = authed_page
    insert_item(live_server["data_dir"], title="Dune", isbn="9780441013593")
    insert_item(live_server["data_dir"], title="The Hobbit", isbn="9780345339683")
    pg.goto(f"{live_server['url']}/scan")
    pref = pg.get_by_label("If the ISBN is already in the library", exact=True).first
    with pg.expect_response(lambda response: response.url.endswith("/api/isbn-scans/preference")):
        pref.select_option("copy")
    pg.get_by_label("Process camera scans later").check()
    # Use the page's ordinary scanner callback without requiring a physical webcam.
    pg.evaluate("""() => {
        window.createBarcodeScanner = ({ onDecode }) => {
            window.scannerDecode = onDecode;
            return {engine: 'html5-qrcode', start: async () => {}, stop: async () => {}};
        };
    }""")
    pg.get_by_role("button", name="Scan with Camera").click()
    for code in ("9780441013593", "9780345339683"):
        pg.evaluate("(code) => window.scannerDecode(code)", code)
        expect(pg.get_by_role("status").filter(has_text=code)).to_be_visible()
    pg.evaluate("() => window.scannerDecode('9780345339683')")
    expect(pg.get_by_text("Pending ISBN scans")).to_contain_text("(2)")

    pg.reload()
    expect(pref).to_have_value("copy")
    pg.get_by_text("Pending ISBN scans").click()
    expect(pg.get_by_text("9780441013593", exact=True)).to_be_visible()
    expect(pg.get_by_text("9780345339683", exact=True)).to_be_visible()
    pg.get_by_role("button", name="Process selected scans").click()
    expect(pg.get_by_text("Pending ISBN scans")).to_be_hidden()
    expect(pg.get_by_role("status").filter(has_text="Copy added")).to_be_visible()
