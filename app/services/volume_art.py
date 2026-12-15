"""On-demand, bounded thumbnails for volumes outside the collection."""
import asyncio
from collections import OrderedDict
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic

from xml.etree import ElementTree

import httpx
from PIL import Image, ImageOps

from app.services import authors, book_cover_search, covers, isbn, outbound, series_reference, cover_recovery

_cache = OrderedDict()
_locks = [asyncio.Lock() for _ in range(3)]


def _thumbnail(path):
    try:
        with Image.open(path) as image:
            if min(image.size) < 70 or image.width * image.height > 26_000_000:
                return None
            image.thumbnail((360, 540))
            output = BytesIO()
            ImageOps.exif_transpose(image).convert("RGB").save(output, "JPEG", quality=83)
            return output.getvalue()
    except (OSError, ValueError, Image.DecompressionBombError):
        return None


async def _bnf_codes(client, book, credit):
    """Match printed editions by exact title and creator, rejecting conflicting parts."""
    title = book["title"]
    names = authors.parse((credit or "").replace(" / ", ", "))
    words = authors.normalize(names[0].name) if names else []
    if not words or len(title) > 160 or book.get("series_label"):
        return []
    term = title.replace('"', " ").replace(chr(92), " ")
    try:
        response, body = await outbound.fetch_capped(
            client, series_reference.BNF_URL, max_bytes=600_000, retries=0,
            params={"version": "1.2", "operation": "searchRetrieve", "maximumRecords": 20,
                    "recordSchema": "unimarcxchange",
                    "query": f'bib.title adj "{term}" and bib.author all "{words[-1]}" and bib.unimarc:doctype all "am"'},
        )
        if response.status_code != 200 or not body:
            return []
        root = ElementTree.fromstring(body)
    except (httpx.HTTPError, ElementTree.ParseError):
        return []
    codes = []
    for record in root.findall(".//{*}recordData/{*}record"):
        for field in series_reference._fields(record, "200"):
            if field.get("i") or field.get("h") or not authors.matches(names[0].name, field.get("f")):
                continue
            if series_reference.title_key(field.get("a", "")) != series_reference.title_key(title):
                continue
            for value in series_reference._fields(record, "010"):
                pair = isbn.canonical_isbn_pair(value.get("a"))
                if pair and pair[0] not in codes:
                    codes.append(pair[0])
    return sorted(codes, reverse=True)[:3]


async def _fetch(book, credit, api_key):
    pair = isbn.stored_isbn_pair(book.get("isbn"), book.get("comparison_isbn"))
    credit = book.get("authors") or credit
    async with httpx.AsyncClient(timeout=6) as client:
        title = book["title"]
        gcd_url = None
        if not pair and book.get("source") == "gcd":
            gcd_url = await cover_recovery.gcd_cover(
                {**book, "language": "fr", "media_type": "comic", "isbn": None, "isbn10": None}, {},
            )
        if not pair and not gcd_url and (not title or title.startswith(book["series_name"] + " #")):
            return None
        codes = [pair[0]] if pair else [] if gcd_url else await _bnf_codes(client, book, credit)
        urls = [f"https://images.epagine.fr/{code[-3:]}/{code}_1_75.jpg" for code in codes]
        if gcd_url:
            urls.append(gcd_url)
        elif pair:
            urls.append(f"https://covers.openlibrary.org/b/isbn/{pair[0]}-M.jpg?default=false")
        elif not urls:
            result = await book_cover_search.search_related(
                title, credit, book["series_name"], client, google_api_key=api_key,
            )
            urls = [entry["thumbnail"] for entry in (result.payload or [])[:3]]
        with TemporaryDirectory() as tmp:
            for url in urls:
                if not covers.is_allowed_cover_url(url):
                    continue
                if await covers._download(url, "0.jpg", client, retry_timeouts=False, destination=Path(tmp)):
                    data = await asyncio.to_thread(_thumbnail, Path(tmp) / "0.jpg")
                    if data:
                        return data
    return None


async def thumbnail(scope, book, credit, api_key):
    key = (scope, book["art_key"], credit)
    async with _locks[hash(key) % len(_locks)]:
        expiry, data = _cache.get(key, (0, None))
        if monotonic() < expiry:
            return data
        try:
            data = await asyncio.wait_for(_fetch(book, credit, api_key), timeout=18)
        except (TimeoutError, httpx.HTTPError, OSError):
            data = None
        _cache[key] = (monotonic() + (86400 if data else 1800), data)
        _cache.move_to_end(key)
        while len(_cache) > 96:
            _cache.popitem(last=False)
        return data
