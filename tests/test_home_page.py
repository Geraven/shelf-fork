"""User-facing coverage for Shelf's collection Home page."""

import json
import re

from app.services import tags
from tests.conftest import _insert_item


def test_root_renders_home_instead_of_redirecting_to_browse(admin_client):
    response = admin_client.get("/", follow_redirects=False)
    assert response.status_code == 200
    assert "<h1" in response.text
    assert ">Recently added<" in response.text
    assert 'data-testid="library-main-nav"' in response.text
    assert 'id="home-search"' in response.text
    assert 'data-testid="home-summary"' not in response.text


def test_home_links_to_browse_without_replacing_it(admin_client):
    html = admin_client.get("/").text
    assert 'href="/catalogue"' in html
    assert 'href="/catalogue?book_group=comics"' in html
    assert 'href="/to-buy"' in html
    assert 'href="/browse"' in html
    assert 'data-nav-tab="catalogue"' in html
    assert admin_client.get("/browse").status_code == 200


def test_home_renders_summary_and_recent_items(admin_client, db):
    first = _insert_item(db, title="Older Item", media_type="book", owned=1)
    second = _insert_item(db, title="Newest Item", media_type="dvd", owned=0, wishlisted=True)
    db.execute(
        "UPDATE items SET created_at = '2026-01-01 00:00:00' WHERE id = ?",
        (first,),
    )
    db.execute(
        "UPDATE items SET created_at = '2026-01-02 00:00:00' WHERE id = ?",
        (second,),
    )
    db.commit()

    html = admin_client.get("/").text
    assert "Newest Item" in html
    assert "Older Item" in html
    assert 'data-testid="home-recent-items"' in html
    assert 'data-testid="home-media-types"' not in html
    assert "Wishlist" in html


def test_viewer_home_does_not_offer_scan_action(viewer_client):
    html = viewer_client.get("/").text
    assert 'data-nav-tab="catalogue"' in html
    assert "Scan item" not in html


def test_unauthenticated_root_still_uses_existing_login_redirect(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code in (302, 303, 307)
    assert response.headers["location"] in ("/login", "/setup")


def _mark(db, user, item_id, status):
    db.execute(
        "INSERT INTO user_item_state (user_id, item_id, reading_status) VALUES (?, ?, ?)",
        (user["id"], item_id, status),
    )
    db.commit()


def test_reading_strips_absent_when_nothing_is_marked(admin_client, db):
    _insert_item(db, title="Plain Item", media_type="book", owned=1, isbn="9780000000001")
    db.commit()
    html = admin_client.get("/").text
    assert 'data-testid="home-in-progress"' not in html
    assert 'data-testid="home-up-next"' not in html
    assert 'data-testid="home-recent-items"' in html


def test_reading_strips_list_own_items_with_see_all_links(admin_client, admin_user, db):
    reading = _insert_item(db, title="Mid Book", media_type="book", owned=1, isbn="9780000000002")
    wanted = _insert_item(db, title="Queued Book", media_type="book", owned=1, isbn="9780000000003")
    _insert_item(db, title="Unmarked Book", media_type="book", owned=1, isbn="9780000000004")
    _mark(db, admin_user, reading, "reading")
    _mark(db, admin_user, wanted, "want_to_read")

    html = admin_client.get("/").text
    in_progress = html.split('data-testid="home-in-progress"')[1].split("</section>")[0]
    up_next = html.split('data-testid="home-up-next"')[1].split("</section>")[0]
    assert "Mid Book" in in_progress and "Queued Book" not in in_progress
    assert "Queued Book" in up_next and "Mid Book" not in up_next
    assert "Unmarked Book" not in in_progress + up_next
    assert 'href="/browse?reading_status=reading"' in html
    assert 'href="/browse?reading_status=want_to_read"' in html
    assert 'data-testid="home-recent-items"' in html
    assert "Unmarked Book" in html.split('data-testid="home-recent-items"')[1]


def test_in_progress_dvd_caption_reads_watching(admin_client, admin_user, db):
    dvd = _insert_item(db, title="Film Night", media_type="dvd", owned=1)
    _mark(db, admin_user, dvd, "reading")
    html = admin_client.get("/").text
    in_progress = html.split('data-testid="home-in-progress"')[1].split("</section>")[0]
    assert "Watching" in in_progress


def test_browse_reading_status_filter_narrows_to_marked_items(admin_client, admin_user, db):
    reading = _insert_item(db, title="Mid Book", media_type="book", owned=1, isbn="9780000000005")
    _insert_item(db, title="Idle Book", media_type="book", owned=1, isbn="9780000000006")
    _mark(db, admin_user, reading, "reading")
    html = admin_client.get("/browse?reading_status=reading").text
    assert "Mid Book" in html
    assert "Idle Book" not in html


# --- the reading goal row ---------------------------------------------------------

def _goal_put(user, value, year, household_id=1):
    from app.database import get_db
    with get_db() as db:
        db.execute("INSERT INTO user_settings (user_id, key, value) VALUES (?, ?, ?)",
                   (user["id"], f"reading_goal.{household_id}.{year}", value))


def _goal_year():
    from app.routers import pages
    return pages._today().year


def test_reading_goal_is_available_only_in_statistics(admin_client, admin_user):
    _goal_put(admin_user, "3", _goal_year())
    home = admin_client.get("/").text
    stats = admin_client.get("/stats").text
    assert 'data-testid="home-reading-goal"' not in home
    assert 'data-testid="reading-goal-progress"' in stats


def test_home_groups_legacy_books_and_keeps_scope_when_opening_catalogue(admin_client, db):
    bd = _insert_item(db, title="River Adventure", isbn=None, series_name="River")
    tags.attach_tags(db, bd, ["BD"])
    comic = _insert_item(db, title="Super City", isbn=None)
    tags.attach_tags(db, comic, ["Comics"])
    _insert_item(db, title="Unrelated Novel", isbn=None)
    _insert_item(db, title="Space Story", isbn=None, media_type="comic", series_name="Space")
    db.commit()

    home = admin_client.get("/?book_group=comics&series_scope=standalone").text
    assert 'name="book_group" value="comics"' in home
    assert 'action="/catalogue"' in home
    assert 'name="series_scope" value="standalone"' in home
    assert "Super City" in home
    assert all(title not in home for title in ("River Adventure", "Unrelated Novel", "Space Story"))
    full = admin_client.get("/browse?book_group=bd&series_scope=series&q=Adventure").text
    assert "River Adventure" in full and "Super City" not in full


def test_catalogue_layouts_keep_grouping_and_minimal_cover_captions(admin_client, db):
    _insert_item(db, title="River Adventure", isbn=None, media_type="comic", owned=1,
                 authors="Author One", publish_year=2017, series_name="River", series_position=1)
    _insert_item(db, title="River Return", isbn=None, media_type="comic", owned=1,
                 series_name="river", series_position=2)
    _insert_item(db, title="Independent Comic", isbn=None, media_type="comic")
    db.commit()

    url = "/catalogue?book_group=comics&series_scope=series&q=Adventure"
    covers = admin_client.get(url).text
    assert 'data-layout="covers"' in covers
    assert covers.count('href="/series/River?from=comics&amp;series_scope=series&amp;q=Adventure"') == 1
    assert "Author One · 2017" in covers and "2 owned" in covers and "2 / ?" not in covers
    assert "Independent Comic" not in covers
    assert 'data-layout="titles"' in admin_client.get(url + "&layout=titles").text
    assert 'data-layout="titles"' in admin_client.get(url).text
    assert 'data-layout="list"' in admin_client.get(url + "&layout=list").text


def test_catalogue_orders_the_table_and_returns_to_the_active_rayon(admin_client, db):
    _insert_item(db, title="Last by title", isbn=None, authors="Adam", publish_year=2017,
                 media_type="comic", series_name="Élan", series_position=1)
    item = _insert_item(db, title="First by title", isbn=None, authors="Zoé", publish_year=2026, media_type="comic")
    db.commit()

    response = admin_client.get("/catalogue?book_group=comics&layout=list&order=authors")
    assert response.status_code == 200
    assert 'aria-sort="ascending"' in response.text
    assert response.text.index('/series/%C3%89lan?from=comics') < response.text.index(f'/item/{item}?from=comics')
    assert admin_client.get("/catalogue?book_group=comics&q=elan").text.count('/series/%C3%89lan?from=comics') == 1
    series = admin_client.get("/series/%C3%89lan?from=comics").text
    assert 'href="/catalogue?book_group=comics" class="library-back"' in series


def test_to_buy_recalculates_owned_volumes_and_keeps_reference_order(admin_client, db):
    for number in (1, 3):
        _insert_item(db, title=f"River Book {number}", isbn=None, media_type="comic",
                     owned=1, series_name="River", series_position=number)
    books = [
        {"title": f"River Book {number}", "hardcover_book_id": None,
         "series_position": number, "source": "gcd"}
        for number in (4, 3, 1, 2)
    ]
    db.execute(
        "INSERT INTO series_meta (name, hc_total, hc_missing, hc_books, hc_checked_at) "
        "VALUES ('River', 4, 4, ?, CURRENT_TIMESTAMP)", (json.dumps(books),),
    )
    db.commit()

    covers = admin_client.get("/catalogue?book_group=comics").text
    assert "2 / 4 volumes owned" in covers
    response = admin_client.get("/to-buy?book_group=all")
    assert response.status_code == 200
    assert re.findall('class="volume-step" data-status="([^"]+)"', response.text) == [
        "owned", "missing", "owned", "missing",
    ]
    assert "River Book 2" in response.text and "River Book 4" in response.text
    assert '#2 · To buy' in response.text and '#4 · To buy' in response.text
    assert 'href="/series/River?from=buy&amp;book_group=all"' in response.text


def test_to_buy_uses_verified_publications_and_recognizes_ungrouped_owned_title(admin_client, db):
    _insert_item(db, title="La Quête des héros perdus", isbn=None, authors="David Gemmell",
                 owned=1, series_name="Cycle de Drenaï")
    druss = _insert_item(db, title="Druss la légende", isbn=None, authors="David Gemmell", owned=1)
    _insert_item(db, title="Unverified volume", isbn=None, series_name="No reference",
                 series_position=3, owned=1)
    db.commit()

    catalogue = admin_client.get("/catalogue?book_group=books&series_scope=series").text
    assert "2 / 11 volumes owned" in catalogue
    purchases = admin_client.get("/to-buy?book_group=all").text
    assert f'href="/item/{druss}?from=buy&amp;book_group=all" aria-label="Druss la légende"' in purchases
    assert "Waylander" in purchases
    assert "No reference" not in purchases


def test_series_returns_follow_the_origin_and_restore_catalogue_filters(admin_client, db):
    from html import unescape

    item = _insert_item(db, title="Navigation BD", isbn=None, series_name="Navigation BD",
                        series_position=1, media_type="comic", owned=1, cover_path="covers/test.jpg")
    tags.attach_tags(db, item, ["BD"])
    _insert_item(db, title="Navigation Novel", isbn=None, series_name="Navigation Novel", series_position=1)
    db.commit()

    whole_catalogue = admin_client.get("/catalogue?layout=list").text
    assert "Navigation BD" in whole_catalogue and "Navigation Novel" in whole_catalogue
    assert "/covers/test.jpg" in whole_catalogue

    url = "/catalogue?book_group=bd&series_scope=series&layout=list&order=authors&direction=desc&q=Navigation"
    listing = admin_client.get(url).text
    series_url = unescape(re.search(r'href="(/series/Navigation%20BD[^"]+)"', listing).group(1))
    series = admin_client.get(series_url).text
    album_url = unescape(re.search(rf'href="(/item/{item}\?[^"]+)"', series).group(1))
    album = admin_client.get(album_url).text
    assert unescape(re.search(r'href="([^"]+)" class="library-back" data-testid="item-back"', album).group(1)) == series_url
    assert "Back to series" not in album
    assert unescape(re.search(r'href="([^"]+)" class="library-back" data-testid="series-back"', series).group(1)) == url

    hub = admin_client.get("/series?book_group=bd&q=Navigation&completion=incomplete").text
    assert 'data-series-name="Navigation BD"' in hub and 'data-series-name="Navigation Novel"' not in hub
    direct_album_url = unescape(re.search(rf'href="(/item/{item}\?[^"]+)"', hub).group(1))
    from_hub = admin_client.get(direct_album_url).text
    assert "Back to series" in from_hub
    assert 'href="/series?book_group=bd&amp;completion=incomplete&amp;q=Navigation"' in from_hub


def test_series_hub_uses_verified_volumes_for_completeness(admin_client, db):
    for title in ("Reine des batailles", "Le Faucon éternel"):
        _insert_item(db, title=title, isbn=None, authors="David Gemmell", owned=1, series_name="La Reine Faucon")
    _insert_item(db, title="L'Épée de l'orage", isbn=None, authors="David Gemmell", owned=1, series_name="Rigante")
    db.commit()

    hub = admin_client.get("/series").text
    assert "2 / 2 volumes owned" in hub
    assert "1 / 4 volumes owned" in hub
    assert re.search(r'data-series-name="La Reine Faucon"[^>]+data-hc-missing="0"', hub)
    assert re.search(r'data-series-name="Rigante"[^>]+data-hc-missing="3"', hub)


def test_paolini_long_title_counts_as_volume_four(admin_client, db):
    for number, (title, isbn) in enumerate([
        ("Eragon", "9782747014403"),
        ("L’Aîné", "9782747014557"),
        ("Brisingr", "9782747014564"),
        ("L'héritage ou La crypte des âmes", "9782747028554"),
    ], 1):
        _insert_item(db, title=title, isbn=isbn, authors="Christopher Paolini",
                     series_name="L’Héritage", series_position=number, owned=1)
    db.commit()
    catalogue = admin_client.get("/catalogue?book_group=books&series_scope=series")
    assert "4 / 4 volumes owned" in catalogue.text
    purchases = admin_client.get("/to-buy?book_group=all")
    assert purchases.status_code == 200
    assert "L’Héritage" not in purchases.text
