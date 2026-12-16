"""French Urban Comics trade volumes, anchored by a local edition ISBN."""
from datetime import date
from html import unescape
import re

import httpx

from app.services import outbound
from app.services.isbn import canonical_isbn_pair

_ROOT = "https://www.urban-comics.com/"
_MONTHS = "janvier février mars avril mai juin juillet août septembre octobre novembre décembre".split()


_YEARS = "un deux trois quatre cinq six sept huit neuf dix".split()


def _parse(page, name, number, *, annual=False):
    from app.services.series_reference import title_key
    title = re.search(r'<h1[^>]*>([^<]+)</h1>', page)
    ean = re.search(r'EAN\s*:</b>\s*(\d{13})', page)
    when = re.search(r'Date de sortie\s*:</b>\s*(\d+)(?:er)? (\w+) (\d{4})', page)
    if not (title and ean and when and canonical_isbn_pair(ean[1])):
        return None
    label = unescape(title[1])
    suffix = f"Année {_YEARS[number - 1]}" if annual else f"Tome {number}"
    if title_key(label) != title_key(f"{name} {suffix}"):
        return None
    try:
        released = date(int(when[3]), _MONTHS.index(when[2].lower()) + 1, int(when[1]))
    except ValueError:
        return None
    return dict(title=label, series_position=number, hardcover_book_id=None, source="urban",
                isbn=ean[1], release_date=released.isoformat(), authors="")


async def published(name, local, *, diagnostics=None):
    from app.services.series_reference import title_key
    diagnostics = diagnostics if diagnostics is not None else set()
    anchors = {}
    for item in local:
        fields = dict(item)
        if fields.get("provisional"):
            continue
        pair = canonical_isbn_pair(fields.get("isbn"))
        pos = item["series_position"]
        if pair and pair[0].startswith(("97910268", "978236577")) and pos and 1 <= pos <= 99 and int(pos) == pos:
            anchors.setdefault(int(pos), set()).add(pair[0])
    if not anchors:
        return None

    # Nomad has its own URLs, headings and ISBNs, even for an identical
    # series name. Never combine links from different collections.
    names = [name]
    if not title_key(name).startswith("urban comics nomad "):
        names.append(f"Urban Comics Nomad {name}")
    async with httpx.AsyncClient(timeout=6) as client:
        for edition in names:
            try:
                books = await _edition(client, edition, anchors, diagnostics)
            except httpx.HTTPError:
                diagnostics.add("urban_unavailable")
                continue
            if books:
                return books
    return None


async def _edition(client, name, anchors, diagnostics):
    from app.services.series_reference import title_key
    slug = title_key(name).replace(" ", "-")

    annual = slug == "urban-comics-nomad-injustice"
    if annual and max(anchors) > len(_YEARS):
        return None

    async def read(n):
        suffix = f"annee-{_YEARS[n - 1]}" if annual else f"tome-{n}"
        url = f"{_ROOT}{slug}-{suffix}/"
        response, raw = await outbound.fetch_capped(client, url, retries=0, max_bytes=1_000_000)
        if response.status_code != 200 or not raw:
            if response.status_code == 429 or response.status_code >= 500:
                diagnostics.add("urban_unavailable")
            return None, ""
        page = raw.decode("utf8", errors="replace")
        book = _parse(page, name, n, annual=annual)
        if book:
            if n in anchors and book["isbn"] not in anchors[n]:
                diagnostics.add("urban_mismatch")
                return None, ""
            book["reference_url"] = url
        return book, page

    anchor = min(anchors)
    first, page = await read(anchor)
    if not first:
        return None
    prefix = rf'href="{re.escape(_ROOT)}(?:produit/)?{re.escape(slug)}-'
    if annual:
        years = re.findall(prefix + r'annee-([a-z]+)/"', page)
        if any(year not in _YEARS for year in years):
            return None
        numbers = {_YEARS.index(year) + 1 for year in years} | {anchor}
    else:
        numbers = {int(n) for n in re.findall(prefix + r'tome-([1-9][0-9]?)/"', page)} | {anchor}
    if len(numbers) > 20 or numbers != set(range(1, max(numbers) + 1)) or not anchors.keys() <= numbers:
        return None
    books = []
    for n in sorted(numbers):
        book = first if n == anchor else (await read(n))[0]
        if not book:
            return None
        if book["release_date"] <= date.today().isoformat():
            books.append(book)
    return books or None
