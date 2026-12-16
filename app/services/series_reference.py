"""Find and verify numbered volumes in public bibliographic catalogues."""
import asyncio
import json
import re
import unicodedata
from collections import defaultdict
from datetime import date
from xml.etree import ElementTree

import httpx

from app.services import outbound
from app.services.isbn import canonical_isbn_pair

BNF_URL = "https://catalogue.bnf.fr/api/SRU"
GCD_URL = "https://www.comics.org/api/v2/"
PAGE_SIZE = 100
MAX_PAGES = 4
_POSITION = re.compile(r"(?:tome|vol(?:ume)?\.?|livre|n[°o])?\s*\[?(\d{1,4})\]?", re.I)


def title_key(text):
    text = unicodedata.normalize("NFKD", text.casefold())
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = re.sub(r"\b(?:1(?:er|re|ere)|premier(?:e)?)\s+partie\b", "partie 1", text)
    text = re.sub(r"\b(?:2(?:e|de|eme)|second(?:e)?|deuxieme)\s+partie\b", "partie 2", text)
    text = re.sub(r",?\s+(i{1,2})$", lambda m: f" partie {len(m[1])}", text)
    return " ".join(re.findall(r"\w+", text))


def _fields(record, tag):
    fields = []
    for node in record.findall("{*}datafield"):
        if node.get("tag") == tag:
            values = {}
            for child in node:
                values.setdefault(child.get("code"), child.text or "")
            fields.append(values)
    return fields


def _catalogued_volumes(root, name):
    """Use the numbered 461 collection links, rather than keywords or ISBN variants."""
    name_key = title_key(name)
    for record in root.findall(".//{*}recordData/{*}record"):
        title_fields = _fields(record, "200")
        if not title_fields:
            continue
        fields = title_fields[0]
        if not fields.get("a"):
            continue
        year_fields = _fields(record, "214") + _fields(record, "210")
        years = [int(year) for field in year_fields for year in re.findall(r"\b\d{4}\b", field.get("d", ""))]
        if years and min(years) > date.today().year:
            continue
        for collection in _fields(record, "461"):
            authority = collection.get("0", "")
            number = _POSITION.fullmatch(collection.get("v", "").strip())
            if not authority or not number or title_key(collection.get("t", "")) != name_key:
                continue
            position = int(number[1])
            part = fields.get("h", "")
            if _POSITION.fullmatch(part.strip()):
                part = ""
            title = " — ".join(dict.fromkeys(
                text.strip() for text in (fields["a"], fields.get("e", ""), part, fields.get("i", "")) if text.strip()
            ))
            codes = {pair[0] for field in _fields(record, "010")
                     if (pair := canonical_isbn_pair(field.get("a")))}
            yield authority, position, {
                **({"isbn": next(iter(codes))} if len(codes) == 1 else {}),
                "title": title, "authors": "",
                "hardcover_book_id": None, "series_position": position, "source": "bnf",
            }


def _same_title(left, right):
    left, right = (title_key(t).replace(" partie ", " ") for t in (left, right))
    return bool(left and right and (left == right or re.fullmatch(re.escape(right) + r" [12]", left)
                                   or re.fullmatch(re.escape(left) + r" [12]", right)))


def _compatible(left, right):
    shared = left.keys() & right.keys()
    return bool(shared) and all(_same_title(left[n]["title"], right[n]["title"]) for n in shared)


def select_volumes(rows, local):
    """Confirm an edition against local titles and merge compatible reprints."""
    groups = defaultdict(dict)
    for authority, number, book in rows:
        groups[authority].setdefault(number, book)

    def score(books):
        return sum(
            _same_title(books[pos]["title"], item["title"])
            if (pos := item["series_position"]) in books
            else pos is None and any(_same_title(book["title"], item["title"]) for book in books.values())
            for item in local
        )

    ranked = sorted(groups.values(), key=lambda group: (score(group), len(group)), reverse=True)
    if not ranked or not score(ranked[0]):
        return None
    known = dict(ranked[0])
    for candidate in ranked[1:]:
        if _compatible(known, candidate):
            for number, book in candidate.items():
                known.setdefault(number, book)
        elif score(candidate) >= score(ranked[0]):
            return None
    return [known[n] for n in sorted(known)]


async def _bnf_books(name, local):
    # A local suffix can distinguish an edition (e.g. Justice League — New 52).
    # If we try the shorter title, the local titles still have to authenticate
    # the edition. Quoted SRU operands must not contain CQL delimiters.
    titles = dict.fromkeys((name, name.partition(" — ")[0]))
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            for title in titles:
                term = title.replace('"', " ").replace("\\", " ").strip()
                if not term or len(term) > 160:
                    continue
                params = {
                    "version": "1.2", "operation": "searchRetrieve",
                    "query": f'bib.title adj "{term}" and bib.unimarc:doctype all "am"',
                    "recordSchema": "unimarcxchange", "maximumRecords": PAGE_SIZE,
                }
                records = []
                for page in range(MAX_PAGES):
                    response, body = await outbound.fetch_capped(
                        client, BNF_URL, params={**params, "startRecord": 1 + page * PAGE_SIZE},
                        max_bytes=2_000_000, retries=0,
                    )
                    if response.status_code != 200 or not body:
                        return None
                    root = ElementTree.fromstring(body)
                    count = root.findtext("{*}numberOfRecords")
                    if not count or not count.isdecimal() or int(count) > PAGE_SIZE * MAX_PAGES:
                        break
                    records.extend(_catalogued_volumes(root, title))
                    if (page + 1) * PAGE_SIZE >= int(count):
                        if books := select_volumes(records, local):
                            return books
                        break
    except (httpx.HTTPError, ElementTree.ParseError):
        return None
    return None


async def _gcd_page(client, path, **params):
    response, body = await outbound.fetch_capped(
        client, GCD_URL + path, params=params, max_bytes=2_000_000, retries=0,
    )
    if response.status_code != 200 or not body:
        return None
    data = json.loads(body)
    return data if isinstance(data, dict) and isinstance(data.get("results"), list) else None


async def _gcd_rows(title, language):
    """Fetch numbered non-variant issues for one catalogue title."""
    try:
        # Anonymous access is bounded; abandon queries with too many plausible editions.
        async with httpx.AsyncClient(timeout=5, headers={"User-Agent": "Shelf-Fork/series", "Accept": "application/json"}) as client:
            params = {"name": title, "page_size": 100}
            if language:
                params["language"] = language
            series = await _gcd_page(client, "series/", **params)
            if series is None or series.get("next"):
                return None
            candidates = [
                row["id"] for row in series["results"]
                if isinstance(row, dict) and isinstance(row.get("name"), str)
                and title_key(row["name"]) == title_key(title) and isinstance(row.get("id"), int)
            ]
            if len(candidates) > 3:
                return None
            entries = []
            for series_id in candidates:
                for page in range(1, MAX_PAGES + 1):
                    batch = await _gcd_page(client, "issues/", series=series_id, page=page,
                                            page_size=100, variant_of="false")
                    if batch is None:
                        return None
                    for issue in batch["results"]:
                        parsed = _gcd_issue(issue)
                        if parsed:
                            entries.append((series_id, parsed["series_position"], parsed))
                    if not batch.get("next"):
                        break
                else:
                    return None
            return entries
    except (httpx.HTTPError, ValueError):
        return None


def _gcd_issue(issue):
    if not isinstance(issue, dict):
        return None
    number = _POSITION.fullmatch(str(issue.get("number", "")))
    label = issue.get("title") or ""
    published = issue.get("on_sale_date") or issue.get("key_date") or ""
    if not number or not isinstance(label, str) or issue.get("variant_of"):
        return None
    if not label.strip() and not (published or issue.get("isbn")):
        return None
    if isinstance(published, str) and re.fullmatch(r"\d{4}(?:-\d{2}){0,2}", published):
        if published > date.today().isoformat()[:len(published)]:
            return None
    return {
        "title": label.strip(), "authors": "", "hardcover_book_id": None,
        "series_position": int(number[1]), "source": "gcd",
        "cover_url": issue.get("cover_url"), "isbn": issue.get("isbn"),
    }


async def _gcd_books(name, local):
    languages = {r["language"] for r in local if r["language"] in ("fr", "en")}
    language = next(iter(languages)) if len(languages) == 1 else None
    for title in dict.fromkeys((name, name.partition(" — ")[0])):
        rows = await _gcd_rows(title, language)
        if rows is None:
            return None
        # The series result is stored persistently, but cover URLs can expire.
        entries = [
            (series_id, pos, {k: v for k, v in book.items() if k != "cover_url" and (k != "isbn" or canonical_isbn_pair(v))})
            for series_id, pos, book in rows
        ]
        if books := select_volumes(entries, local):
            return books
    return None


async def _within_budget(coro):
    try:
        return await asyncio.wait_for(coro, timeout=30)
    except TimeoutError:
        return None


async def get_series_books(name, local, *, include_comics=False, diagnostics=None):
    """Prefer a confirmed longer comic run when both sources agree."""
    from app.services import urban_comics
    try:
        urban = await asyncio.wait_for(urban_comics.published(name, local, diagnostics=diagnostics), timeout=30)
    except (TimeoutError, httpx.HTTPError):
        if diagnostics is not None:
            diagnostics.add("urban_unavailable")
        urban = None
    if urban:
        return urban
    bnf = _within_budget(_bnf_books(name, local))
    if not include_comics and not any(row["media_type"] in ("comic", "manga") for row in local):
        return await bnf
    bnf, gcd = await asyncio.gather(bnf, _within_budget(_gcd_books(name, local)))
    if not gcd:
        return bnf
    if bnf:
        if len(gcd) <= len(bnf):
            return bnf
        first = {b["series_position"]: b["title"] for b in bnf}
        second = {b["series_position"]: b["title"] for b in gcd}
        shared = {n for n in first.keys() & second.keys() if second[n]}
        agrees = sum(_same_title(first[n], second[n]) for n in shared)
        # Exact agreement is sufficient for a short run. For long runs,
        # tolerate minor title/cataloguing errors when at least 90% agree.
        exact = shared and agrees == len(shared)
        mostly = agrees >= 10 and agrees * 10 >= len(shared) * 9
        if not (exact or mostly):
            return bnf
    return [
        {**book, "title": book["title"] or f'{name} #{book["series_position"]}'}
        for book in gcd
    ]
