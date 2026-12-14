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
    pref = pg.get_by_label("How to process ISBN scans", exact=True).first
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
    expect(pg.get_by_text("9780441013593", exact=True)).to_be_visible()
    expect(pg.get_by_text("9780345339683", exact=True)).to_be_visible()
    pg.get_by_role("button", name="Process selected scans").click()
    expect(pg.get_by_test_id("isbn-queue-heading")).to_have_text("Pending ISBN scans (0)")
    expect(pg.get_by_role("status").filter(has_text="Copy added")).to_be_visible()


def test_batch_sounds_only_for_new_confirmed_isbns_and_rejected_codes(live_server, authed_page):
    pg = authed_page
    captures = []

    def observe_capture(route):
        if route.request.method == "POST":
            captures.append(route)
        else:
            route.continue_()

    pg.route("**/api/isbn-scans", observe_capture)
    pg.add_init_script('''(() => {
        window.scanTones = [];
        window.AudioContext = class {
            state = 'suspended';
            currentTime = 0;
            resume() {
                this.state = 'running';
                return Promise.resolve();
            }
            createOscillator() {
                const pitches = [];
                return {
                    frequency: {setValueAtTime: pitch => pitches.push(pitch)},
                    start() { window.scanTones.push(pitches); },
                    stop() {}, connect() {}, disconnect() {}
                };
            }
            createGain() {
                return {
                    gain: {setValueAtTime() {}, linearRampToValueAtTime() {}},
                    connect() {}, disconnect() {}
                };
            }
        };
    })()''')

    def start_camera():
        pg.evaluate('''() => {
            window.createBarcodeScanner = ({ onDecode, onMiss }) => {
                window.scannerDecode = onDecode;
                window.scannerMiss = onMiss;
                return {engine: 'zxing', start: async () => {}, stop: async () => {}};
            };
        }''')
        pg.get_by_test_id("isbn-batch-start").click()

    pg.goto(f"{live_server['url']}/scan")
    start_camera()
    queue = pg.get_by_test_id("isbn-queue")
    heading = pg.get_by_test_id("isbn-queue-heading")
    for code in ("9780441013593", "9780345339683", "0441013597", "9780441013593"):
        pg.evaluate("code => scannerDecode(code)", code)
    expect(heading).to_have_text("Pending ISBN scans (2)")
    expect(queue.get_by_text("Saving ISBN…", exact=True).filter(visible=True)).to_have_count(2)
    assert len(captures) == 1
    assert pg.evaluate("scanTones") == []

    with pg.expect_request(lambda request: request.url.endswith("/api/isbn-scans")
                           and request.method == "POST" and request.post_data_json["isbn"] == "9780345339683"):
        captures[0].continue_()
    expect(queue.get_by_text("Saving ISBN…", exact=True).filter(visible=True)).to_have_count(1)
    assert pg.evaluate("scanTones") == [[880, 1175]]
    assert len(captures) == 2
    captures[1].continue_()
    expect(queue.get_by_text("Saving ISBN…", exact=True).filter(visible=True)).to_have_count(0)

    pg.evaluate('''() => {
        scannerMiss();
        scannerDecode('9780441013594');
        scannerDecode('9780441013594');
        scannerDecode('9780441013593');
    }''')
    expect(pg.get_by_text("Invalid ISBN. Check the number and try again. · 9780441013594",
                          exact=True)).to_be_visible()
    assert pg.evaluate("scanTones") == [[880, 1175], [880, 1175], [310, 210]]
    expect(heading).to_have_text("Pending ISBN scans (2)")

    pg.reload()
    expect(heading).to_have_text("Pending ISBN scans (2)")
    start_camera()
    pg.evaluate("scannerDecode('9780441013593')")
    expect(queue.get_by_text("9780441013593", exact=True)).to_have_count(1)
    assert pg.evaluate("scanTones") == []
    assert len(captures) == 2


def test_batch_keeps_video_running_and_recovers_an_unconfirmed_capture(live_server, authed_page):
    pg = authed_page
    pg.goto(f"{live_server['url']}/scan")
    pg.evaluate("""() => {
        window.scannerStarts = 0;
        window.createBarcodeScanner = ({ onDecode }) => {
            window.scannerDecode = onDecode;
            return {engine: 'zxing', start: async () => { window.scannerStarts++; }, stop: async () => {}};
        };
    }""")
    start = pg.get_by_test_id("isbn-batch-start")
    start.click()
    queue = pg.get_by_test_id("isbn-queue")
    held = []

    def hold_first_scan(route):
        if route.request.method == "POST" and not held:
            held.append(route)
        else:
            route.continue_()

    pg.route("**/api/isbn-scans", hold_first_scan)
    for code in ("9780261102217", "9780547928227"):
        pg.evaluate("(code) => scannerDecode(code)", code)
        expect(queue.locator("li").first).to_contain_text(code)
    expect(queue.get_by_text("Saving ISBN…", exact=True).filter(visible=True)).to_have_count(2)
    assert len(held) == 1
    expect(pg.get_by_role("button", name="Stop Camera")).to_be_visible()
    assert pg.evaluate("scannerStarts") == 1
    held[0].continue_()
    expect(queue.get_by_text("Saving ISBN…", exact=True).filter(visible=True)).to_have_count(0)
    pg.unroute("**/api/isbn-scans", hold_first_scan)

    captures = []

    def lose_first_confirmation(route):
        if route.request.method != "POST":
            route.continue_()
            return
        captures.append(route.request.post_data_json["capture_key"])
        accepted = route.fetch()
        assert accepted.ok
        if len(captures) == 1:
            route.abort()
        else:
            route.fulfill(response=accepted)

    pg.route("**/api/isbn-scans", lose_first_confirmation)
    pg.evaluate("scannerDecode('9780547928210')")
    expect(pg.get_by_role("button", name="Retry saving ISBN")).to_be_visible()
    with pg.expect_response(lambda response: response.url.endswith("/api/isbn-scans")
                            and response.request.method == "POST" and response.ok):
        pg.reload()
    expect(start).to_have_text("Resume batch scan", use_inner_text=True)
    expect(pg.get_by_role("button", name="Retry saving ISBN")).to_be_hidden()
    assert len(captures) == 2 and captures[0] == captures[1]
    for code in ("9780261102217", "9780547928227", "9780547928210"):
        expect(queue.get_by_text(code, exact=True)).to_have_count(1)

    pg.get_by_label("Type an ISBN").fill("0-441-17271-7")
    pg.get_by_role("button", name="Add to scan queue").click()
    expect(queue.locator("li").first).to_contain_text("9780441172719")

    start.click()
    pg.get_by_role("button", name="Stop Camera").click()
    expect(start).to_have_text("Start batch scan", use_inner_text=True)
    expect(queue.get_by_text("9780547928210", exact=True)).to_be_visible()


def test_zxing_reads_two_barcodes_from_the_same_live_video(live_server, authed_page):
    pg = authed_page
    pg.goto(f"{live_server['url']}/scan")
    pg.evaluate("""() => {
        const canvas = document.createElement('canvas');
        canvas.width = 700;
        canvas.height = 320;
        const ctx = canvas.getContext('2d');
        let frame = '';
        window.showIsbn = (bits) => { frame = bits; };
        window.cameraStarts = 0;
        navigator.mediaDevices.getUserMedia = async () => {
            window.cameraStarts++;
            return canvas.captureStream(15);
        };
        function draw() {
            ctx.fillStyle = 'white';
            ctx.fillRect(0, 0, canvas.width, canvas.height);
            ctx.fillStyle = 'black';
            Array.from(frame).forEach((bit, i) => {
                if (bit === '1') ctx.fillRect(112 + i * 5, 65, 5, 190);
            });
            requestAnimationFrame(draw);
        }
        draw();
    }""")
    pg.get_by_test_id("isbn-batch-start").click()
    queue = pg.get_by_test_id("isbn-queue")
    for isbn, bits in (
        ("9782070360024", "10101110110001001001101100011010010001000110101010100001010100001110010111001011011001011100101"),
        ("9782253004226", "10101110110001001001101100100110111001011110101010111001011100101011100110110011011001010000101"),
    ):
        pg.evaluate("bits => showIsbn(bits)", bits)
        expect(queue.locator("li").first).to_contain_text(isbn, timeout=12_000)
    assert pg.evaluate("cameraStarts") == 1
    pg.get_by_role("button", name="Stop Camera").click()
    expect(queue.get_by_text("9782070360024", exact=True)).to_have_count(1)
    expect(queue.get_by_text("9782253004226", exact=True)).to_have_count(1)


def test_typed_refresh_uses_the_isbn_queue_and_reports_the_link(live_server, authed_page):
    pg = authed_page
    pg.goto(f"{live_server['url']}/scan")
    pref = pg.get_by_label("How to process ISBN scans", exact=True).first
    with pg.expect_response(lambda response: response.url.endswith("/api/isbn-scans/preference")):
        pref.select_option("refresh")

    def pretend_provider_result(route):
        assert route.request.post_data_json["action"] == "refresh"
        route.fulfill(json={"status": "linked", "item_id": 1})

    pg.route("**/api/isbn-scans/*/process", pretend_provider_result)
    form = pg.locator('form[data-after-request="clear-scan-input"]')
    field = form.locator('input[name="isbn"]')
    field.fill("9780141439587")
    with pg.expect_response(lambda r: r.url.endswith("/api/isbn-scans") and r.request.method == "POST") as captured:
        field.press("Enter")
    receipt = captured.value.json()
    expect(pg.get_by_role("status").filter(has_text="ISBN added to the existing entry")).to_be_visible()
    expect(field).to_have_value("")
    pg.unroute("**/api/isbn-scans/*/process", pretend_provider_result)
    pg.reload()
    waiting = pg.get_by_test_id("isbn-queue").locator("li").filter(has_text=receipt["isbn"])
    waiting.get_by_role("button", name="Remove scan").click()
    expect(waiting).to_have_count(0)
    with pg.expect_response(lambda response: response.url.endswith("/api/isbn-scans/preference")):
        pref.select_option("review")
