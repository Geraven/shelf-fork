"""The series list — one query for the /series page and the v1 API."""
from app import browse_filters
from app.config import BOOK_MEDIA_TYPES
from app.services import book_identity, library_catalogue, lists, series_completeness, series_names, series_number


def find_gaps(positions: list) -> list[int]:
    """Missing integer positions between 1 and the highest whole-numbered
    position. Fractional positions (novellas: 2.5) are ignored for gap math."""
    ints = set()
    for p in positions:
        if p is None:
            continue
        try:
            f = float(p)
        except (TypeError, ValueError):
            continue
        if f.is_integer() and f >= 1:
            ints.add(int(f))
    if not ints:
        return []
    return [n for n in range(1, max(ints) + 1) if n not in ints]


def series_list(db, *, name: str | None = None, q: str | None = None, book_group: str = "", whole_series: bool = False) -> list[dict]:
    """Every series in the library, largest first, with its items and metadata.

    `name` keeps only the series whose name, outer spaces trimmed, equals it,
    ignoring ASCII case. `q` keeps only the series whose name contains it as
    a literal substring, ignoring accents and case (so
    `élan` finds `Élan`; the grouping below uses `series_names.key`, which
    folds ASCII only, so this search is looser than identity); it is applied
    in Python after grouping, not as SQL LIKE, which folds ASCII only and
    treats `%`/`_` as wildcards. A blank `name` or `q` counts as absent. Both
    callers, the /series page and the v1 API (`api_v1.py:618`, which
    deliberately takes no filter), keep the default and see every series.

    Each entry carries `book_family`: True when any of its items has a media
    type in `BOOK_MEDIA_TYPES`. The card offers Check and Watch only then (#263).
    """
    name = (name or "").strip() or None
    q = (q or "").strip() or None
    where = "WHERE i.series_name IS NOT NULL AND TRIM(i.series_name) != '' "
    params: list = []
    if name is not None:
        # TRIM: a legacy row stored with outer spaces still opens its page.
        where += "AND " + series_names.MATCH_SQL.format(col="i.series_name") + " "
        params.append(series_names.key(name))
    group_where, group_params = browse_filters.build_where({"book_group": book_group})
    if group_where:
        # Select series by category, retaining all their holdings. Otherwise a
        # differently tagged volume can reappear as a false purchase.
        if whole_series:
            where += ("AND TRIM(i.series_name) COLLATE NOCASE IN "
                      "(SELECT TRIM(i.series_name) FROM items_live i " + group_where + ") ")
        else:
            where += "AND " + group_where.removeprefix("WHERE ") + " "
        params.extend(group_params)
    rows = db.execute(
        f"SELECT i.id, i.title, i.subtitle, i.isbn, i.isbn10, {book_identity.PROVISIONAL_SQL} AS provisional, i.authors, i.publish_year, i.cover_path, i.series_name, "
        "i.series_position, i.series_label, i.owned, i.reading_status, i.media_type, i.hardcover_book_id, "
        f"{lists.WISHLISTED_SQL} AS wishlisted "
        "FROM items_live i " + where +
        "ORDER BY i.series_name COLLATE NOCASE, "
        "i.series_position IS NULL, i.series_position, i.title COLLATE NOCASE",
        params,
    ).fetchall()
    meta_rows = {
        series_names.key(r["name"]): dict(r)
        for r in db.execute(
            "SELECT name, description, source, complete, purchases_closed, hc_total, hc_missing, hc_checked_at, hc_books "
            "FROM series_meta_live"
        ).fetchall()
    }
    for meta in meta_rows.values():
        # A NULL hc_books is a check from before 0.113.0 stored the list, and
        # keeps its counts. A non-NULL value that fails the shape check reads
        # as never checked: no counts, no ✓ Complete — the same definition the
        # series page and Watch all use (#273).
        raw = meta.pop("hc_books")
        stored = series_completeness.parse_stored_books(raw) if raw is not None else None
        meta["reference_source"] = series_completeness.reference_source(stored)
        meta["reference_books"] = stored if meta["reference_source"] != "hardcover" else None
        if raw is not None and stored is None:
            meta["hc_total"] = meta["hc_missing"] = meta["hc_checked_at"] = None
    watches = {
        series_names.key(r["series_name"]): r["check_state"]
        for r in db.execute("SELECT series_name, check_state FROM release_watches_live").fetchall()
    }

    # One series is one TRIM + ASCII-NOCASE identity (`series_names.key`), the
    # same as every series route (#272). "Dune Saga", "dune saga" and
    # " Dune Saga " are one card; "Élan" and "élan" are two.
    series: dict[str, dict] = {}
    for r in rows:
        spelling = r["series_name"].strip(" ")
        entry = series.setdefault(
            series_names.key(spelling),
            {"name": spelling, "items": [], "_spellings": {}},
        )
        entry["_spellings"][spelling] = entry["_spellings"].get(spelling, 0) + 1
        entry["items"].append(dict(r))

    if q is not None:
        needle = library_catalogue.search_text(q)
        series = {
            k: entry for k, entry in series.items()
            if needle in library_catalogue.search_text(entry["name"])
        }

    for entry in series.values():
        # Display spelling: the most common variant, ties broken by binary sort
        # order so the choice is deterministic across runs.
        spellings = entry.pop("_spellings")
        entry["name"] = min(spellings.items(), key=lambda kv: (-kv[1], kv[0]))[0]

    for entry in series.values():
        # Natural order (3.9 < 3.10, 44 < 44a); stable, so the SQL title order
        # survives within equal keys.
        entry["items"].sort(
            key=lambda i: series_number.sort_key(i["series_position"], i.get("series_label"))
        )

    for entry in series.values():
        entry["owned_count"] = sum(1 for i in entry["items"] if i["owned"])
        entry["wishlist_count"] = sum(1 for i in entry["items"] if i["wishlisted"])
        entry["gaps"] = find_gaps([i["series_position"] for i in entry["items"]])
        key = series_names.key(entry["name"])
        meta = meta_rows.get(key)
        entry["description"] = meta["description"] if meta else None
        entry["description_source"] = meta["source"] if meta else None
        entry["purchases_closed"] = bool(meta and meta["purchases_closed"])
        entry["complete"] = meta["complete"] if meta else None
        entry["hc_total"] = meta["hc_total"] if meta else None
        entry["hc_missing"] = meta["hc_missing"] if meta else None
        if meta and meta["reference_books"]:
            books = [item for item in entry["items"] if item["media_type"] in BOOK_MEDIA_TYPES]
            statuses = series_completeness.classify(meta["reference_books"], books)
            entry["hc_missing"] = statuses.count("missing")
        entry["hc_checked_at"] = meta["hc_checked_at"] if meta else None
        entry["reference_source"] = meta["reference_source"] if meta else ""
        entry["book_family"] = any(i["media_type"] in BOOK_MEDIA_TYPES for i in entry["items"])
        entry["watched"] = key in watches
        entry["watch_state"] = watches.get(key) or ""

    # Largest series first; ties alphabetical
    return sorted(series.values(), key=lambda s: (-len(s["items"]), s["name"].casefold()))
