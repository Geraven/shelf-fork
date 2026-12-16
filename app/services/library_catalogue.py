"""Catalogue cards and acquisition views over the active library."""
from collections import defaultdict
from unicodedata import combining, normalize

from app import browse_filters
from app.config import BOOK_MEDIA_TYPES
from app.services import bibliography as bib, book_identity, lists, published_series, series_completeness, series_names, series_number


SORT_FIELDS = ("title", "authors", "publish_year")


def search_text(text):
    folded = text.casefold().replace("œ", "oe").replace("æ", "ae").replace("’", "'")
    compact = folded.replace("-", "").replace(" ", "")
    if compact and compact.rstrip("x").isdigit() and len(compact) >= 4:
        return compact
    return "".join(char for char in normalize("NFD", folded) if not combining(char))


def order_entries(entries, layout, field, descending):
    if layout == "covers":
        return entries
    if layout == "titles":
        field, descending = "title", False
    known = [entry for entry in entries if entry.get(field)]
    unknown = [entry for entry in entries if not entry.get(field)]
    key = (lambda entry: entry[field]) if field == "publish_year" else (lambda entry: search_text(entry[field]))
    return sorted(known, key=key, reverse=descending) + unknown


def _reference_lists(db):
    return {
        series_names.key(row["name"]): series_completeness.parse_stored_books(row["hc_books"])
        for row in db.execute("SELECT name, hc_books FROM series_meta_live WHERE hc_books IS NOT NULL")
    }


def _volume_key(item):
    return series_number.for_row(item) or series_completeness.title_key(item["title"])


def _owned_count(items):
    return len({_volume_key(item) for item in items if item["owned"]})


def catalogue(db, filters, query, *, group_series):
    where, params = browse_filters.build_where(filters)
    media_types = tuple(sorted(BOOK_MEDIA_TYPES))
    placeholders = ", ".join("?" for _ in media_types)
    restriction = f"i.media_type IN ({placeholders})"
    where = f"{where} AND {restriction}" if where else f"WHERE {restriction}"
    items = [dict(row) for row in db.execute(
        f"SELECT i.id, i.title, i.subtitle, i.authors, i.publish_year, i.isbn, i.isbn10, {book_identity.PROVISIONAL_SQL} AS provisional, i.series_name, "
        "i.series_position, i.series_label, i.cover_path, i.media_type, i.owned, "
        f"i.hardcover_book_id, {lists.WISHLISTED_SQL} AS wishlisted "
        f"FROM items_live i {where} ORDER BY i.title COLLATE NOCASE, i.id",
        (*params, *media_types),
    )]
    grouped = defaultdict(list)
    for item in items:
        key = series_names.key(item["series_name"] or "") if group_series else ""
        grouped[key or item["id"]].append(item)
    references = _reference_lists(db) if group_series else {}
    profiles = bib.profiles(db) if group_series else {}
    unassigned = published_series.unassigned_volumes(db) if group_series else []

    query = search_text(query)
    entries = []
    for key, volumes in grouped.items():
        if query and not any(
            query in search_text(str(item[field] or ""))
            for item in volumes for field in ("title", "subtitle", "series_name", "authors", "isbn", "isbn10")
        ):
            continue
        if not isinstance(key, str):
            entries.append({**volumes[0], "series": None})
            continue
        volumes.sort(key=lambda i: series_number.sort_key(i["series_position"], i["series_label"]))
        first = volumes[0]
        cover = next((item["cover_path"] for item in volumes if item["cover_path"]), None)
        authors = next((item["authors"] for item in volumes if item["authors"]), None)
        profile = bib.profile(first["series_name"], volumes, profiles, references.get(key))
        books = bib.selected(profile) if profile["managed"] else published_series.released(references.get(key))
        years = [
            year for year in (item["publish_year"] for item in volumes) if isinstance(year, int) and year > 0
        ]
        years.extend(book["year"] for book in books or () if isinstance(book.get("year"), int) and book["year"] > 0)
        owned = _owned_count(volumes)
        if books:
            # Compare the same set of volumes on both sides of the counter.
            holdings = bib.holdings(db, books, volumes, unassigned)
            owned = series_completeness.classify(books, holdings).count("owned")
        entries.append({
            **first, "title": first["series_name"].strip(" "), "series": first["series_name"].strip(" "),
            "cover_path": cover, "authors": authors, "publish_year": min(years) if years else None,
            "owned": owned, "known_total": len(books) if books else None,
        })
    return sorted(entries, key=lambda e: (e["title"].casefold(), e["id"]))


def acquisitions(db, series_entries, query="", *, include_closed=False):
    query = search_text(query)
    references = _reference_lists(db)
    unassigned = published_series.unassigned_volumes(db)
    profiles = bib.profiles(db)
    cards = []
    for series in series_entries:
        if series.get("purchases_closed") and not include_closed:
            continue
        local = [item for item in series["items"] if item["media_type"] in BOOK_MEDIA_TYPES]
        if not local:
            continue
        cached = references.get(series_names.key(series["name"]))
        profile = bib.profile(series["name"], local, profiles, cached)
        books = bib.selected(profile) if profile["managed"] else published_series.released(cached)
        local = bib.holdings(db, books, local, unassigned)
        result = series_completeness.build_result(series["name"], books or [], local, None)
        volumes = result["books"] + result.get("local_volumes", [])
        volumes.sort(key=lambda b: series_number.sort_key(
            series_completeness.position(b["series_position"]), b["number"],
        ))
        missing = [volume for volume in volumes if volume["status"] != "owned"]
        if query and not any(query in search_text(value) for value in [
            series["name"], *(volume["title"] for volume in volumes),
            *(volume.get("isbn") or volume.get("comparison_isbn") or "" for volume in volumes),
            *(item.get("subtitle") or "" for item in local),
            *(item["authors"] or "" for item in local),
        ]):
            continue
        if missing:
            cards.append({"name": series["name"], "volumes": volumes, "missing": missing})
    return sorted(cards, key=lambda card: card["name"].casefold())
