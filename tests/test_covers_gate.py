"""SR-covers T7 — /covers/ needs a session of any role.

Before this, `/covers/` was in the auth skip list and anyone who could reach
the port could walk `/covers/1.jpg … /covers/N.jpg` (trashed and never-shared
items included) and probe `preview_<isbn13>.jpg` for unsaved scans.
"""
import pytest

from tests.conftest import _insert_item

JPEG = b"\xff\xd8\xff\xe0" + b"\x02" * 3000
MAGIC = (b"\xff\xd8\xff", b"\x89PNG", b"GIF8", b"RIFF")


def _seed(db):
    """An item cover, a trashed item's cover and a scan preview, all on disk."""
    from app.services import covers, item_write

    live = _insert_item(db, title="Live", isbn=None, upc="000000000101")
    covers.set_item_cover(db, live, covers.store_cover(f"{live}.jpg", JPEG), touch=False)
    trashed = _insert_item(db, title="Trashed", isbn=None, upc="000000000102")
    covers.set_item_cover(db, trashed, covers.store_cover(f"{trashed}.jpg", JPEG), touch=False)
    item_write.trash_item(db, trashed)
    covers.store_cover("preview_9780441172719.jpg", JPEG)
    db.commit()
    return [f"/covers/{live}.jpg", f"/covers/{trashed}.jpg", "/covers/preview_9780441172719.jpg"]


class TestAnonymous:
    def test_every_cover_redirects_to_login_with_no_image(self, client, admin_user, db):
        for url in _seed(db):
            r = client.get(url, follow_redirects=False)
            assert r.status_code == 303, url
            assert r.headers["location"] == "/login"
            assert not r.content.startswith(MAGIC)

    def test_with_no_users_it_redirects_to_setup(self, client, db):
        url = _seed(db)[0]
        r = client.get(url, follow_redirects=False)
        assert r.status_code == 303
        assert r.headers["location"] == "/setup"
        assert not r.content.startswith(MAGIC)


class TestSignedIn:
    @pytest.mark.parametrize("role_client", ["viewer_client", "editor_client", "admin_client"])
    def test_any_role_gets_the_bytes_privately(self, request, role_client, db):
        c = request.getfixturevalue(role_client)
        url = _seed(db)[0]
        r = c.get(url)
        assert r.status_code == 200
        assert r.content == JPEG
        cc = r.headers["cache-control"]
        assert "private" in cc and "no-cache" in cc

    def test_revalidation_still_answers_304(self, admin_client, db):
        url = _seed(db)[0]
        first = admin_client.get(url)
        again = admin_client.get(url, headers={"If-None-Match": first.headers["etag"]})
        assert again.status_code == 304

    def test_post_is_still_refused_by_the_static_mount(self, admin_client, db):
        """The CSRF skip list split changed no mutating behaviour: 405, as on main."""
        url = _seed(db)[0]
        assert admin_client.post(url).status_code == 405


def test_the_skip_lists_are_separate_and_neither_holds_covers():
    """Each middleware reads its own list. (Equal constant tuples are interned,
    so identity proves nothing; which name each stage reads is the decision.)"""
    import inspect

    from app import main

    assert "/covers/" not in main._SKIP_AUTH_PREFIXES
    assert "/covers/" not in main._SKIP_CSRF_PREFIXES
    auth = inspect.getsource(main.AuthMiddleware.dispatch)
    csrf = inspect.getsource(main.CSRFMiddleware.dispatch)
    assert "_SKIP_AUTH_PREFIXES" in auth and "_SKIP_CSRF_PREFIXES" not in auth
    assert "_SKIP_CSRF_PREFIXES" in csrf and "_SKIP_AUTH_PREFIXES" not in csrf


def test_versioned_cover_is_private_and_refreshes_after_replace(admin_client, db, admin_user):
    from app.services import covers, cover_cache
    from app import household
    url = _seed(db)[0]
    def path():
        with household.household_scope(1), household.user_scope(admin_user["id"]):
            return "/" + cover_cache.browser_path(url[1:])
    first = path()
    detail = admin_client.get("/item/" + url.split("/")[-1].split(".")[0])
    assert first in detail.text
    response = admin_client.get(first)
    assert response.content == JPEG
    assert "private" in response.headers["cache-control"]
    assert "immutable" in response.headers["cache-control"]
    assert "Cookie" in response.headers["vary"]
    assert admin_client.get(first).content == JPEG
    assert admin_client.get(first, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
    covers.store_cover(url.split("/")[-1], JPEG[:-1] + b"z")
    assert path() != first
    assert admin_client.get(path()).content == JPEG[:-1] + b"z"
    assert "no-cache" in admin_client.get(first).headers["cache-control"]


def test_cache_evicts_lru_by_byte_budget(tmp_path, monkeypatch):
    from collections import OrderedDict
    from app.services import cover_cache
    monkeypatch.setattr(cover_cache, "_entries", OrderedDict())
    monkeypatch.setattr(cover_cache, "_size", 0)
    monkeypatch.setattr(cover_cache, "LIMIT", 7)
    for name in "abac":
        path = tmp_path / name
        if not path.exists():
            path.write_bytes(b"abc")
        assert cover_cache.read(path, cover_cache.version(path.stat())) == b"abc"
    assert [key[0].name for key in cover_cache._entries] == ["a", "c"]
    assert cover_cache._size == 6


def test_thumbnail_versions_and_access(admin_client, db, admin_user):
    from io import BytesIO
    from PIL import Image
    from app.services import covers, cover_cache
    from app import household

    url = _seed(db)[0]
    buf = BytesIO()
    Image.new("RGB", (480, 720), "navy").save(buf, "JPEG")
    covers.store_cover(url.split("/")[-1], buf.getvalue())
    with household.household_scope(1), household.user_scope(admin_user["id"]):
        paths = ["/" + cover_cache.browser_path(url[1:], width) for width in (120, 240)]
    responses = [admin_client.get(p) for p in paths]
    assert [Image.open(BytesIO(r.content)).size for r in responses] == [(120, 180), (240, 360)]
    assert responses[0].headers["etag"] != responses[1].headers["etag"]
    assert admin_client.get(url).content == buf.getvalue()
    for path, response in zip(paths, responses):
        assert response.headers["content-type"] == "image/webp"
        assert "Cookie" in response.headers["vary"]
        assert admin_client.head(path).headers["content-length"] == str(len(response.content))
        assert admin_client.get(path, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
    covers.store_cover(url.split("/")[-1], JPEG)
    assert "no-cache" in admin_client.get(paths[0]).headers["cache-control"]
    admin_client.cookies.clear()
    assert admin_client.get(paths[0], follow_redirects=False).status_code == 303
