"""Display-only publication metadata. Never affects eligibility or matching."""
from datetime import date
import json
from pathlib import Path
import re

from app.services.isbn import stored_isbn_pair

_DATES = json.loads(Path(__file__).with_suffix(".json").read_text("utf8"))


def _format(value):
    # Some catalogues encode unknown components as 00.
    raw = str(value)
    if not re.fullmatch(r"[1-9]\d{3}(?:-\d{2}){0,2}", raw):
        return None
    parts = raw.split("-")
    while parts[-1] == "00":
        parts.pop()
    try:
        date(*map(int, parts + ["01"] * (3 - len(parts))))
    except ValueError:
        return None
    return "/".join(reversed(parts))


def publication_label(book, local=None, name=""):
    """Keep the supplied precision. An edition must never inherit another ISBN's date."""
    if label := _format(book.get("release_date")) or _format(book.get("on_sale_date")):
        return label
    item = dict(local) if local is not None else {}
    if item.get("provisional"):
        item = {}
    code = book.get("isbn") or book.get("comparison_isbn")
    if code and not isinstance(code, str):
        return _format(book.get("year"))
    pair = stored_isbn_pair(item.get("isbn"), item.get("isbn10"))
    if code and pair and code != pair[0]:
        item = {}
    known = _DATES["isbn"].get(code or (pair and pair[0]))
    if not code and not pair and book.get("source") == "bibliography" and book.get("lang", "fr") == "fr":
        # Only the named French reference, never a guess by volume number.
        known = _DATES["fr"].get(name, {}).get(book.get("title"))
    year = _format(book.get("year")) or _format(item.get("publish_year"))
    if known and (not year or known["date"][:4] == year):
        return _format(known["date"])
    return year
