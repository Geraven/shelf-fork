from tests.conftest import _insert_item


def test_close_and_resume_series(admin_client, db):
    name = "Jurassic Park"
    _insert_item(db, title="Le Parc jurassique", authors="Michael Crichton", isbn=None,
                 owned=1, series_name=name, series_position=1)
    db.commit()
    url = "/api/series/purchases"
    assert "Le Monde perdu" in admin_client.get("/to-buy?book_group=all").text
    for _ in range(2):
        r = admin_client.post(url, data={"name": name, "closed": "1"})
        assert r.headers["HX-Refresh"] == "true"
    assert name not in admin_client.get("/to-buy?book_group=all").text
    assert "Le Monde perdu" not in admin_client.get("/to-buy?book_group=all&q=Jurassic").text
    assert 'name="closed" value="0"' in admin_client.get("/series?completion=incomplete").text
    assert "Le Monde perdu" in admin_client.get("/series/Jurassic%20Park").text
    assert db.execute("SELECT complete FROM series_meta_live WHERE name=?", (name,)).fetchone()[0] is None
    assert admin_client.post(url, data={"name": name, "closed": "0"}).status_code == 200
    assert "Le Monde perdu" in admin_client.get("/to-buy?book_group=all").text


def test_purchase_visibility_guards(admin_client):
    url = "/api/series/purchases"
    payload = {"name": "Unknown", "closed": "1"}
    assert admin_client.post(url, data=payload).status_code == 404
    assert admin_client.post(url, data={**payload, "closed": "2"}).status_code == 400


def test_viewer_cannot_close(viewer_client):
    assert viewer_client.post("/api/series/purchases", data={"name": "Unknown", "closed": "1"}).status_code == 403
