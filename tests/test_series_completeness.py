"""Pure tests for app/services/series_completeness.py — no client, no database.

The matching cases are the ones tests/test_series.py pins through
/api/series/check, restated as direct calls so the module's contract is
pinned where it lives.
"""
import copy

from app.services import buy_links, series_completeness as sc


def _local(id_, title, pos=None, *, owned=1, wishlisted=0, hc_id=None):
    return {"id": id_, "title": title, "owned": owned, "wishlisted": wishlisted,
            "hardcover_book_id": hc_id, "series_position": pos}


def _book(hc_id, title, pos, authors="A"):
    return {"hardcover_book_id": hc_id, "title": title, "authors": authors,
            "cover_url": None, "year": 2000, "series_position": pos}


class TestHelpers:
    def test_title_key_folds_case_space_and_typographic_quotes(self):
        assert sc.title_key("  Ender’s “Game”  ") == "ender's \"game\""
        assert sc.title_key(None) == ""

    def test_position_parses_numbers_and_refuses_the_rest(self):
        assert sc.position("2.5") == 2.5
        assert sc.position(3) == 3.0
        assert sc.position(None) is None
        assert sc.position("x") is None


class TestClassify:
    def test_id_and_title_passes(self):
        # Each local row can match through one key only: row 1 by its
        # Hardcover ID (its title differs and it has no position), row 2 by
        # its title (no ID, no position). Deleting either exact-match branch
        # leaves that book to the fallback, which finds nothing, so it reads
        # "missing" and this goes red.
        local = [
            _local(1, "Der Wüstenplanet", None, hc_id=101),
            _local(2, "Dune Messiah", None, owned=0, wishlisted=1),
            _local(3, "Die Kinder des Wüstenplaneten", None, owned=0, hc_id=103),
        ]
        books = [_book(101, "Dune", 1), _book(102, "DUNE MESSIAH", 2),
                 _book(103, "Children of Dune", 3), _book(104, "God Emperor of Dune", 4)]
        assert sc.classify(books, local) == ["owned", "wishlist", "missing", "missing"]

    def test_typographic_apostrophe_matches_by_title(self):
        assert sc.classify([_book(601, "Ender's Game", 1)],
                           [_local(1, "Ender’s Game")]) == ["owned"]

    def test_position_fallback_when_title_differs(self):
        local = [_local(1, "Il settimo volume", 7), _local(2, "Il dodicesimo volume", 12)]
        books = [_book(501, "Volume Seven", 7), _book(502, "Volume Eight", 8),
                 _book(503, "Volume Twelve", 12)]
        assert sc.classify(books, local) == ["owned", "missing", "owned"]

    def test_position_fallback_wishlisted_row(self):
        local = [_local(1, "Il terzo volume", 3, owned=0, wishlisted=1)]
        assert sc.classify([_book(501, "Volume Three", 3)], local) == ["wishlist"]

    def test_position_fallback_skips_claimed_rows(self):
        local = [_local(1, "Dune", 2, hc_id=101)]
        books = [_book(101, "Dune", 1), _book(102, "Dune Messiah", 2)]
        assert sc.classify(books, local) == ["owned", "missing"]

    def test_title_match_claims_its_row_whatever_the_listing_order(self):
        local = [_local(1, "Dune", 2)]
        books = [_book(702, "Dune Messiah", 2), _book(701, "Dune", 1)]
        assert sc.classify(books, local) == ["missing", "owned"]

    def test_owned_wins_a_shared_position_over_an_unowned_match(self):
        local = [_local(1, "The Complete Saga", 1), _local(2, "Dune", 1, owned=0)]
        assert sc.classify([_book(801, "Dune", 1)], local) == ["owned"]

    def test_owned_wins_a_shared_position_over_a_wishlisted_match(self):
        local = [_local(1, "The Complete Saga", 1),
                 _local(2, "Dune", 1, owned=0, wishlisted=1)]
        assert sc.classify([_book(1001, "Dune", 1)], local) == ["owned"]

    def test_empty_local_reads_every_book_missing(self):
        assert sc.classify([_book(1, "A", 1), _book(2, "B", 2)], []) == ["missing", "missing"]


class TestBuildResult:
    def test_shape_and_counts(self):
        local = [_local(1, "Dune", 1, hc_id=101), _local(2, "Dune Messiah", 2, owned=0, wishlisted=1)]
        books = [_book(101, "Dune", 1), _book(102, "Dune Messiah", 2), _book(103, "Children", 3)]
        result = sc.build_result("Dune Saga", books, local, None)
        assert list(result) == ["ok", "series", "total", "missing", "wishlisted",
                                "books", "buy_links_disclosure"]
        assert (result["ok"], result["series"], result["total"],
                result["missing"], result["wishlisted"]) == (True, "Dune Saga", 3, 1, 1)
        assert [b["status"] for b in result["books"]] == ["owned", "wishlist", "missing"]
        assert all(b["series_name"] == "Dune Saga" for b in result["books"])
        # Only a missing row carries buy_links; with buy links off it is empty.
        assert [("buy_links" in b) for b in result["books"]] == [False, False, True]
        assert result["books"][2]["buy_links"] == []
        assert result["buy_links_disclosure"] is None

    def test_buy_links_and_disclosure_when_configured(self):
        cfg = buy_links.BuyLinkConfig(bookshop_id="12345",
                                      bookshop_host=buy_links.DEFAULT_BOOKSHOP_HOST,
                                      amazon_tag=None,
                                      amazon_host=buy_links.DEFAULT_AMAZON_HOST)
        result = sc.build_result("S", [_book(1, "Missing Book", 1)], [], cfg)
        links = result["books"][0]["buy_links"]
        assert links and all(isinstance(link, dict) for link in links)
        assert result["buy_links_disclosure"] == {"bookshop": True}

    def test_leaves_its_input_list_unmodified(self):
        books = [_book(101, "Dune", 1), _book(102, "Dune Messiah", 2)]
        local = [_local(1, "Dune", 1, hc_id=101)]
        before = copy.deepcopy(books)
        result = sc.build_result("Dune Saga", books, local, None)
        assert books == before
        assert all("status" not in b and "series_name" not in b and "buy_links" not in b
                   for b in books)
        assert result["books"][0] is not books[0]


def test_published_series_matches_split_editions_without_counting_duplicates():
    from app.services import published_series

    rows = [
        {**_local(1, "Justicière — Première partie", 3), "series_label": "3a", "authors": "Brandon Sanderson"},
        {**_local(2, "Justicière, partie 1", 3), "series_label": "3 (partie 1)", "authors": "Brandon Sanderson"},
    ]
    books = published_series.for_series("Les Archives de Roshar", rows)
    result = sc.build_result("Les Archives de Roshar", books, rows, None)
    assert result["total"] == 10
    assert result["missing"] == 9
    assert result["books"][4]["status"] == "owned"
    assert result["books"][5]["status"] == "missing"
    assert result["books"][5]["number"] == "3 (partie 2)"
    assert not result.get("local_volumes")


def test_published_books_exclude_future_entries_and_match_unnumbered_holdings():
    from app.services import published_series

    rows = [{**_local(1, "L’épée de l’orage"), "authors": "David Gemmell"}]
    books = published_series.for_series("Rigante", rows)
    future = {"title": "Upcoming", "release_date": "9999-12-01"}
    assert published_series.released(books + [future]) == books
    assert sc.classify(books, rows) == ["owned", "missing", "missing", "missing"]
    assert published_series.for_series("Rigante", [{**rows[0], "authors": "Another Author"}]) is None


def test_repeated_titles_never_reuse_the_same_local_volume():
    for title in ("Red Rabbit", "Rainbow Six", "Album BD"):
        books = [_book(10, title, 1), _book(11, title, 2)]
        one = _local(1, title, 1)
        assert sc.classify(books, [one]) == ["owned", "missing"]
        assert sc.classify(books[::-1], [one]) == ["missing", "owned"]
        assert sc.classify(books, [one, _local(2, title, 2)]) == ["owned", "owned"]
        assert sc.classify(books, [_local(1, title)]) == ["missing", "missing"]


def test_split_parts_and_conflicting_isbn():
    from app.services import book_identity, published_series
    first = dict(_local(1, "La Voie des rois", 1), series_label="1a", authors="Brandon Sanderson",
                 isbn="9782253132905", media_type="book")
    second = dict(first, id=2, series_label="1b")
    books = published_series.for_series("Les Archives de Roshar", [first])
    assert sc.classify(books, [first])[:2] == ["owned", "missing"]
    assert sc.classify(books, [second])[:2] == ["missing", "missing"]
    assert book_identity.distinct_volumes([first, second])
    assert sc.classify(books, [dict(second, provisional=True)])[:2] == ["missing", "owned"]


def test_verified_code_and_search_variants():
    from app.services import library_catalogue, published_series
    row = dict(_local(1, "Titre alternatif", 4), authors="Christopher Paolini", isbn="9782747028554")
    books = published_series.for_series("L’Héritage", [row])
    assert sc.classify(books, [row])[3] == "owned"
    assert sc.classify(books, [dict(row, provisional=True)])[3] == "missing"
    for a, b in [("L’Héritage", "L'Heritage"), ("cœur", "coeur"), ("978-2-7470-2855-4", row["isbn"])]:
        assert library_catalogue.search_text(a) == library_catalogue.search_text(b)


def test_gcd_reserves_verified_editions_before_position_fallback():
    books = [dict(_book(None, title, n), source="gcd", isbn=code) for n, title, code in (
        (4, "Le Vampyre I", "978-2-88890-629-2"),
        (5, "Le Vampyre II", "978-2-88890-666-7"),
        (6, "Le Coup de Grâce I", "978-2-88890-999-6"),
        (7, "Le Coup de Grâce II", "978-2-88890-765-7"),
    )]
    local = [dict(_local(1, "Le Vampire, première partie", 3), series_label="3a", isbn="9782888906292"),
             dict(_local(2, "Le Vampire, deuxième partie", 4), isbn="9782888906667"),
             dict(_local(3, "Le Coup de grâce, première partie", 5), isbn="9782888909996")]
    result = sc.build_result("La Chronique des immortels", books, local, None)
    assert [b.get("local_item_id") for b in result["books"]] == [1, 2, 3, None]
    assert result["missing"] == 1
    assert sc.classify(books, [local[-1]]) == ["missing", "missing", "owned", "missing"]
    assert sc.classify(books, [dict(local[0], provisional=True)]) == ["missing"] * 4
