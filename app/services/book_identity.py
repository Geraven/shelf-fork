"""Identity helpers shared by ISBN scans and catalogue review."""

from app.config import BOOK_MEDIA_TYPES
from app.services import authors, series_names, series_number, series_reference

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
    title_keys = {tuple(authors.normalize(title))}
    if has_title(metadata.get("part_title")):
        title_keys.add(tuple(authors.normalize(metadata["part_title"])))
    title_keys.discard(())
    if not title_keys:
        return None

    volume = series_number.edition_number(metadata)
    title_part = series_reference.title_key(title) if volume is not None else None
    modes = sorted(PRINT_MEDIA_TYPES) if media_type in PRINT_MEDIA_TYPES else [media_type]
    params = ", ".join("?" for _ in modes)
    candidates = [
        row for row in db.execute(
            f"SELECT * FROM items_live WHERE media_type IN ({params}) "
            "AND NULLIF(TRIM(isbn), '') IS NULL AND NULLIF(TRIM(isbn10), '') IS NULL",
            modes,
        )
        if has_title(row["title"])
        and (volume is None or series_number.edition_number(row) in (None, volume))
        and (tuple(authors.normalize(row["title"])) in title_keys
             or (title_part and series_reference.title_key(row["title"]) == title_part))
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
                heading = metadata.get("volume_heading")
                generic = (heading and current and row["source"] in {"bnf", "sudoc"}
                           and row["series_position"] is None
                           and authors.normalize(current) == authors.normalize(heading))
                if has_title(value) and (generic or not has_title(current)):
                    missing[field] = value.strip()
            elif field == "authors":
                if not author_key(current) and author_key(value):
                    missing[field] = value.strip()
            elif not current or not current.strip():
                missing[field] = value.strip()
    series = metadata.get("series_name")
    number = metadata.get("series_position")
    if series and not row["series_name"]:
        missing["series_name"] = series
    same_series = not row["series_name"] or (series and series_names.key(row["series_name"]) == series_names.key(series))
    if number is not None and same_series:
        if row["series_position"] is None:
            missing["series_position"] = number
        if (row["series_position"] in (None, number) and not row["series_label"]
                and metadata.get("series_label")):
            missing["series_label"] = metadata["series_label"]
    return missing


def distinct_volumes(rows):
    # Catch conflicting tomes before a destructive group action.
    return len({number for row in rows if row["media_type"] in BOOK_MEDIA_TYPES
                if (number := series_number.edition_number(row)) is not None}) > 1
