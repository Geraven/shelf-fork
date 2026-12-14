"""Catalogue cards and acquisition views over the active library."""
from collections import defaultdict

from app import browse_filters
from app.config import BOOK_MEDIA_TYPES
from app.services import lists, series_completeness, series_names, series_number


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
        "SELECT i.id, i.title, i.authors, i.publish_year, i.isbn, i.series_name, "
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

    query = query.casefold()
    entries = []
    for key, volumes in grouped.items():
        if query and not any(
            query in (item[field] or "").casefold()
            for item in volumes for field in ("title", "series_name", "authors", "isbn")
        ):
            continue
        if not isinstance(key, str):
            entries.append({**volumes[0], "series": None})
            continue
        volumes.sort(key=lambda i: series_number.sort_key(i["series_position"], i["series_label"]))
        first = volumes[0]
        cover = next((item["cover_path"] for item in volumes if item["cover_path"]), None)
        authors = next((item["authors"] for item in volumes if item["authors"]), None)
        books = references.get(key)
        years = [
            year for year in (item["publish_year"] for item in volumes) if isinstance(year, int) and year > 0
        ]
        years.extend(book["year"] for book in books or () if isinstance(book.get("year"), int) and book["year"] > 0)
        owned = _owned_count(volumes)
        if books:
            # Compare the same set of volumes on both sides of the counter.
            owned = series_completeness.classify(books, volumes).count("owned")
        entries.append({
            **first, "title": first["series_name"].strip(" "), "series": first["series_name"].strip(" "),
            "cover_path": cover, "authors": authors, "publish_year": min(years) if years else None,
            "owned": owned, "known_total": len(books) if books else None,
        })
    return sorted(entries, key=lambda e: (e["title"].casefold(), e["id"]))


def acquisitions(db, series_entries):
    references = _reference_lists(db)
    cards = []
    for series in series_entries:
        local = [item for item in series["items"] if item["media_type"] in BOOK_MEDIA_TYPES]
        if not local:
            continue
        books = references.get(series_names.key(series["name"]))
        if books:
            result = series_completeness.build_result(series["name"], books, local, None)
            volumes = result["books"] + result.get("local_volumes", [])
        else:
            volumes = series_completeness.local_volumes(local)
        volumes.sort(key=lambda b: series_number.sort_key(
            series_completeness.position(b["series_position"]), b["number"],
        ))
        missing = [volume for volume in volumes if volume["status"] != "owned"]
        known = {volume["number"] for volume in volumes}
        gaps = [n for n in series["gaps"] if str(n) not in known] if not series["complete"] else []
        if missing or gaps:
            cards.append({"name": series["name"], "volumes": volumes, "missing": missing, "gaps": gaps})
    return sorted(cards, key=lambda card: card["name"].casefold())
