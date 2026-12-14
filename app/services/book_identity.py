"""Identity helpers shared by ISBN scans and catalogue review."""

from app.services import authors

PRINT_MEDIA_TYPES = frozenset({"book", "comic", "manga"})
DETAIL_FIELDS = ("title", "authors", "publisher", "publish_year", "page_count", "description")


def has_title(value):
    return isinstance(value, str) and bool(value.strip()) and not value.strip().startswith("Unknown — ISBN ")


def author_key(value):
    parsed = authors.parse(value)
    return parsed[0].name_key if parsed else ""


def refresh_candidate(db, media_type, metadata):
    """Find an unnumbered record by full title, with an author when available.

    A physical scan can find an imported comic or manga even if automatic
    media detection defaulted to book. An ebook or audiobook never joins
    that search. False keeps an unresolved receipt in the scan queue.
    """
    title = metadata.get("title")
    if not has_title(title):
        return None
    title_key = authors.normalize(title)
    if not title_key:
        return None

    modes = sorted(PRINT_MEDIA_TYPES) if media_type in PRINT_MEDIA_TYPES else [media_type]
    params = ", ".join("?" for _ in modes)
    candidates = [
        row for row in db.execute(
            f"SELECT * FROM items_live WHERE media_type IN ({params}) "
            "AND NULLIF(TRIM(isbn), '') IS NULL AND NULLIF(TRIM(isbn10), '') IS NULL",
            modes,
        )
        if has_title(row["title"]) and authors.normalize(row["title"]) == title_key
    ]
    if not candidates:
        return None

    scanned_author = author_key(metadata.get("authors"))
    if not scanned_author:
        return False

    matching = [row for row in candidates if author_key(row["authors"]) == scanned_author]
    if matching:
        return matching[0] if len(matching) == 1 else False

    anonymous = [row for row in candidates if not author_key(row["authors"])]
    if not anonymous:
        return None
    return anonymous[0] if len(candidates) == 1 else False


def missing_details(row, metadata):
    """Only copy source fields absent from the existing record."""
    missing = {}
    for field in DETAIL_FIELDS:
        current, value = row[field], metadata.get(field)
        if field in {"publish_year", "page_count"}:
            if not current and type(value) is int and value > 0:
                missing[field] = value
        elif isinstance(value, str) and value.strip():
            if field == "title":
                if not has_title(current) and has_title(value):
                    missing[field] = value.strip()
            elif field == "authors":
                if not author_key(current) and author_key(value):
                    missing[field] = value.strip()
            elif not current or not current.strip():
                missing[field] = value.strip()
    return missing
