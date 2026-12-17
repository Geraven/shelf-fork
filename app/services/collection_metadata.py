"""Read-only lookups. The caller decides whether to persist a suggestion."""
from datetime import date
from html import unescape
import json
import re
from urllib.parse import quote

import httpx

from app.services import bnf, googlebooks, isbn, outbound, series_number, sudoc
from app.services.series_reference import title_key

FIELDS = ("publisher", "publish_year", "description", "page_count", "language")
WIKI = "https://fr.wikipedia.org/"


def clean(field, value):
    if field in ("publish_year", "page_count"):
        if type(value) is not int:
            return None
        low, high = (1450, date.today().year) if field == "publish_year" else (1, 20000)
        return value if low <= value <= high else None
    if not isinstance(value, str):
        return None
    value = " ".join(unescape(re.sub("<[^>]+>", " ", value)).split())
    if field == "language":
        return value if re.fullmatch("[a-z]{2}", value) else None
    if field == "description":
        return value if 60 <= len(value) <= 12000 else None
    if title_key(value) in ("", "s n", "inconnu", "unknown", "editeur inconnu", "sans nom"):
        return None
    return value if len(value) <= 200 else None


def compatible(item, data):
    if item.get("language") and data.get("language") and item["language"] != data["language"]:
        return False
    if item.get("series_position") is not None and data.get("series_position") is not None:
        if item["series_position"] != data["series_position"]:
            return False
        if item.get("series_label") and data.get("series_label"):
            if series_number.for_row(item).casefold() != series_number.for_row(data).casefold():
                return False
    return True


async def edition(item, client, google_key=None, *, fields=FIELDS):
    """Only ISBN-confirmed notices. No title-only fallback for automatic writes."""
    pair = isbn.stored_isbn_pair(item.get("isbn"), item.get("isbn10"))
    if not pair or item.get("provisional"):
        return {}
    missing = {f for f in fields if not str(item.get(f) or "").strip()}
    changes = {}
    for provider in (bnf, sudoc, googlebooks):
        if not missing:
            break
        options = {"api_key": google_key, "unique_edition": True} if provider is googlebooks else {}
        try:
            result = await provider.lookup(pair[0], client, exact_isbn=True, **options)
        except httpx.HTTPError:
            continue
        if result.outcome == "rate_limited":
            break
        data = result.payload
        if not result.found or not compatible({**item, **changes}, data):
            continue
        for field in tuple(missing):
            value = clean(field, data.get(field))
            if value is not None:
                changes[field] = value
                missing.remove(field)
    return changes


async def series(name, authors, client):
    """Use a French series introduction only when title, medium and creator agree."""
    if not name or len(name) > 160 or not authors or name in (".", ".."):
        return None
    # Fixed origin only. Never follow a URL supplied by the article.
    url = WIKI + "api/rest_v1/page/summary/" + quote(name.replace(" ", "_"), safe="")
    response, body = await outbound.fetch_capped(
        client, url, max_bytes=192000, retries=0, follow_redirects=False,
        headers={"User-Agent": "Shelf-Fork/1.0 (https://github.com/Geraven/shelf-fork)"})
    if response.status_code != 200 or not body:
        return None
    article = json.loads(body)
    if article.get("type") != "standard" or title_key(article.get("title", "")) != title_key(name):
        return None
    text = clean("description", article.get("extract"))
    revision = str(article.get("revision") or "")
    if not text or not re.fullmatch(r"[0-9]{1,14}", revision):
        return None
    words = title_key(text)
    if not re.search(r"\b(serie|cycle|saga|trilogie|tetralogie|suite de romans)\b", words):
        return None
    if not re.search(r"\b(romans?|livres?|bande[s]? dessinee[s]?|comics|mangas?|bd|fantasy)\b", words):
        return None
    credits = [title_key(a) for a in re.split(r"[,/;]", authors)]
    if not any(len(c) >= 5 and (" " + c + " ") in (" " + words + " ") for c in credits):
        return None
    return text, WIKI + "w/index.php?oldid=" + revision
