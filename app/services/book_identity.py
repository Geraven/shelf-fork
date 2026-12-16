"""Identity helpers shared by ISBN scans and catalogue review."""

import re
from dataclasses import dataclass

from app.config import BOOK_MEDIA_TYPES
from app.services import authors, isbn, published_series, series_names, series_number
from app.services.title_match import fold_title

# A scan can attach a missing ISBN or refresh one already on the CSV row.
# Only completed receipts for the same record and code count, never duplicates.
# Use the active household, never another library's receipts.
PROVISIONAL_SQL = """CASE WHEN i.source = 'csv_import'
    AND i.media_type IN ('book', 'comic', 'manga')
    AND (NULLIF(TRIM(i.isbn), '') IS NOT NULL OR NULLIF(TRIM(i.isbn10), '') IS NOT NULL)
    THEN (i.id, COALESCE(i.isbn, '')) NOT IN (
        SELECT json_extract(s.result, '$.item_id'), s.isbn FROM pending_isbn_scans s
        WHERE s.household_id = (SELECT household_id FROM temp._scope)
        AND s.finished AND json_valid(s.result) AND json_extract(s.result, '$.status') IN ('linked', 'updated')
        AND json_type(s.result, '$.item_id') = 'integer'
    ) ELSE 0 END"""


PRINT_MEDIA_TYPES = frozenset({"book", "comic", "manga"})
DETAIL_FIELDS = ("title", "authors", "publisher", "publish_year", "page_count", "description")


def has_title(value):
    return isinstance(value, str) and bool(value.strip()) and not value.strip().startswith("Unknown — ISBN ")


def author_keys(value):
    # Imported credits separate contributors with slashes and sometimes
    # append “et coll.” after a named creator.
    credit = re.sub(r"\s+et coll\.?($|(?=\s*[/,]))", "", value or "", flags=re.I)
    return tuple(entry.name_key for entry in authors.parse(credit.replace(" / ", ", ")))


def author_key(value):
    keys = author_keys(value)
    return keys[0] if keys else ""


_NUMBERED_HEADING = re.compile(
    r"^(.+?)[, :–—-]+(?:tome|vol(?:ume)?\.?|n[°º]|numéro|#|t\.?(?=\s*\d))\s*(\d{1,4})\b(?:[, :–—-]+(.+))?$", re.I,
)


def heading_name(title):
    match = _NUMBERED_HEADING.fullmatch(title.strip())
    return match[1] if match else ""


@dataclass(frozen=True)
class VolumeIdentity:
    title: str
    author: str
    series: str
    number: str | None
    heading: bool = False

    @property
    def series_slot(self):
        if self.author and self.series and self.number is not None:
            return self.author, self.series, self.number
        return None


def volume_identity(row, code=None):
    """Normalize edition evidence without rewriting the catalogue record."""
    fields = dict(row)
    title = fields.get("title") or ""
    credits = author_keys(fields.get("authors"))
    credit = credits[0] if credits else ""
    series = published_series.volume_title(fields.get("series_name") or "")
    number = series_number.edition_number(row)
    heading = _NUMBERED_HEADING.fullmatch(title.strip())
    part = fields.get("part_title")
    if heading and number in (None, str(int(heading[2]))):
        heading_series = published_series.volume_title(heading[1])
        heading_series = heading_series.removesuffix(" ancienne collection")
        if not series or series == heading_series:
            series = heading_series
            number = str(int(heading[2]))
            part = part or heading[3] or fields.get("subtitle")
    if not part and fields.get("subtitle") and (
        (series and published_series.volume_title(title) == series)
        or published_series.known_series(title, credits)
    ):
        part = fields["subtitle"]
    pair = None if fields.get("provisional") else isbn.stored_isbn_pair(code or fields.get("isbn"), fields.get("isbn10"))
    unnamed_volume = bool(heading and not part and series and published_series.volume_title(heading[1]) == series)
    if reference := published_series.comparison_volume(
        published_series.volume_title(part or title), " ".join(credits), series, number,
        pair[0] if pair else None, heading=unnamed_volume,
    ):
        title, series, number = reference
        unnamed_volume = False
    else:
        title = part or title
    return VolumeIdentity(fold_title(title), credit, series, number, unnamed_volume)


def refresh_candidate(db, media_type, metadata, code=None):
    """Find an unnumbered record by full title, with an author when available.

    A physical scan can find an imported comic or manga even if automatic
    media detection defaulted to book. An ebook or audiobook never joins
    that search. False keeps an unresolved receipt in the scan queue.
    """
    title = metadata.get("title")
    if not has_title(title):
        return None
    target = volume_identity(metadata, code)
    if not target.title:
        return None
    modes = sorted(PRINT_MEDIA_TYPES) if media_type in PRINT_MEDIA_TYPES else [media_type]
    params = ", ".join("?" for _ in modes)
    candidates = [
        (row, identity) for row in db.execute(
            f"SELECT * FROM items_live WHERE media_type IN ({params}) "
            "AND NULLIF(TRIM(isbn), '') IS NULL AND NULLIF(TRIM(isbn10), '') IS NULL",
            modes,
        )
        if has_title(row["title"])
        and ((identity := volume_identity(row)).title == target.title
             or ((target.heading or identity.heading) and target.series_slot
                 and target.series_slot == identity.series_slot))
        and (not target.series or not identity.series or identity.series == target.series)
        and (target.number is None or identity.number in (None, target.number))
    ]
    if not candidates:
        return None
    if target.author == "un livre dont vous etes le heros":
        return False
    if any((target.number is None) != (other.number is None)
           and target.title == fold_title(target.series or other.series)
           for _, other in candidates):
        return False

    if not target.author:
        return False

    matching = [row for row, identity in candidates if identity.author == target.author]
    if not matching:
        incoming_credits = author_keys(metadata.get("authors"))
        matching = [row for row, identity in candidates if identity.author and (
            identity.author in incoming_credits or target.author in author_keys(row["authors"])
        )]
    if matching:
        return matching[0] if len(matching) == 1 else False

    anonymous = [row for row, identity in candidates if not identity.author]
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


def part_key(number):
    """Compare compact and expanded part labels (1a and 1 (partie 1)) without changing display."""
    match = re.fullmatch(r"(\d+) \(partie ([1-9]|1\d|2[0-6])\)", number)
    return match[1] + chr(96 + int(match[2])) if match else number


def distinct_volumes(rows):
    # Catch conflicting tomes before a destructive group action.
    books = [row for row in rows if row["media_type"] in BOOK_MEDIA_TYPES]
    # Compare what the owner entered before an ISBN can override it.
    raw = [series_number.edition_number(row) for row in books]
    if len({part_key(n) for n in raw if n}) > 1:
        return True
    if len({published_series.volume_title(dict(row).get("series_name") or "") for row in books
            if dict(row).get("series_name")}) > 1:
        return True
    volumes = [volume_identity(row) for row in books]
    return (len({part_key(item.number) for item in volumes if item.number is not None}) > 1
            or len({item.series for item in volumes if item.series}) > 1)
