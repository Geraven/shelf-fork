"""Read-only discovery. Only an editor can promote a candidate."""
from datetime import date, timedelta
from html import unescape
import asyncio
import json
import re
from xml.etree import ElementTree

import httpx

from app.database import get_db, get_setting
from app.services import bibliography as bib, googlebooks, isbn, outbound, series_names, series_reference
from app.services.series_reference import title_key


def due(p, manual=False):
    if p["mode"] == "fixed" or (p["mode"] == "manual" and not manual):
        return False
    if manual:
        return True
    today = date.today()
    for key, days in (("checked", 30), ("attempt", 1)):
        if p.get(key) and date.fromisoformat(p[key]) + timedelta(days=days) > today:
            return False
    return True


def _candidate(title, lang, url, code=None, when="", number=None):
    pair = isbn.canonical_isbn_pair(code)
    try:
        release = date.fromisoformat(when).isoformat()
    except (TypeError, ValueError):
        release = None
    return dict(title=title[:240], lang=lang, reference_url=url, isbn=pair[0] if pair else None,
                release_date=release, series_position=number)


_PUBLISHER = {
    "jack ryan": ("BCF/a-jack-ryan-novel", "Tom Clancy "),
    "dirk pitt": ("AT6/dirk-pitt-adventure", "Clive Cussler "),
}


async def _publisher(client, name):
    """Use only the main series page. US numbering is not French numbering."""
    slug, prefix = _PUBLISHER[series_names.key(name)]
    root = "https://www.penguinrandomhouse.com"
    resp, raw = await outbound.fetch_capped(client, f"{root}/series/{slug}/",
                                           retries=0, max_bytes=1_000_000)
    if resp.status_code != 200 or not raw:
        raise ValueError
    entries = re.findall(
        r'<div class="title">\s*<a href="(/books/[\w/-]+)">([^<]+)</a>\s*</div>\s*<h5>Book (\d+)</h5>',
        raw.decode("utf8", errors="replace"))
    if not entries:
        raise ValueError
    newest = sorted(entries, key=lambda row: int(row[2]), reverse=True)[:6]
    results = []
    for path, title, number in newest:
        title = unescape(title)
        # Some reprints insert a possessive after the creator's name.
        for suffix in ("’s ", "'s ", " "):
            title = title.removeprefix(prefix.strip() + suffix)
        results.append(dict(_candidate(title, "vo", root + path),
                            cycle=f"VO · livre {number}", kind="suite"))
    return results


async def _google(client, name, api_key):
    params = {"q": '"' + name.replace('"', ' ') + '"', "orderBy": "newest",
              "printType": "books", "maxResults": 30}
    resp, raw = await outbound.fetch_capped(client, googlebooks.VOLUMES_URL, params=params,
                                           headers=googlebooks._api_headers(api_key),
                                           retries=0, max_bytes=2_000_000)
    if resp.status_code != 200 or not raw:
        raise ValueError
    data = json.loads(raw)
    if "totalItems" not in data and "items" not in data:
        raise ValueError
    results = []
    for row in data.get("items", []):
        info = row.get("volumeInfo", {})
        title = info.get("title", "")
        subtitle = info.get("subtitle", "")
        if (not title or title_key(name) not in title_key(f"{title} {subtitle}")
                or not re.fullmatch(r"[\w-]+", row.get("id", ""))):
            continue
        lang = info.get("language")
        if lang not in ("fr", "en"):
            continue
        code = next((x["identifier"] for x in info.get("industryIdentifiers", [])
                     if x.get("type") == "ISBN_13"), None)
        results.append(_candidate(f"{title} — {subtitle}" if subtitle else title,
                                  "fr" if lang == "fr" else "vo",
                                  "https://books.google.com/books?id=" + row["id"], code,
                                  info.get("publishedDate")))
    return results


async def _bnf(client, name):
    term = name.replace('"', " ").replace("\\", " ")
    params = {"version": "1.2", "operation": "searchRetrieve", "maximumRecords": 100,
              "recordSchema": "unimarcxchange", "query": f'bib.title adj "{term}" and bib.unimarc:doctype all "am"'}
    resp, raw = await outbound.fetch_capped(client, series_reference.BNF_URL, params=params,
                                           max_bytes=2_000_000, retries=0)
    if resp.status_code != 200 or not raw:
        raise ValueError
    root = ElementTree.fromstring(raw)
    if not (root.findtext("{*}numberOfRecords") or "").isdecimal():
        raise ValueError
    results = []
    fields = series_reference._fields
    for record in root.findall(".//{*}recordData/{*}record"):
        title_fields = fields(record, "200")
        if not title_fields or not title_fields[0].get("a"):
            continue
        link = next((c for c in fields(record, "461") if title_key(c.get("t", "")) == title_key(name)), None)
        if not link:
            continue
        number = series_reference._POSITION.fullmatch(link.get("v", "").strip())
        lang = next((x.get("a") for x in fields(record, "101")), None)
        if lang not in ("fre", "fra", "eng"):
            continue
        title = " — ".join(dict.fromkeys(title_fields[0][k] for k in ("a", "e", "i") if title_fields[0].get(k)))
        code = next((x.get("a") for x in fields(record, "010") if x.get("a")), None)
        ident = record.findtext("{*}controlfield[@tag='001']", "")
        url = "https://catalogue.bnf.fr/" + ("ark:/12148/cb" + ident if re.fullmatch(r"\d{8}[0-9a-z]", ident) else "")
        results.append(_candidate(title, "fr" if lang != "eng" else "vo", url, code,
                                  number=int(number[1]) if number else None))
    return results


def combine(p, found):
    # Reprints with a new ISBN, the same work in VO or a repeated position
    # should never turn into purchases just because a feed lists them again.
    known = set(p["ignored"])
    codes = set()
    numbers = set()
    for b in p["books"] or []:
        known.update(title_key(t) for t in (b["title"], b.get("original"), *b.get("aliases", [])) if t)
        codes.add(b.get("isbn"))
        numbers.add((b.get("lang", "fr"), b["series_position"]))
    out = []
    for b in [*p["suggestions"], *found]:
        key = title_key(b["title"])
        # Bundles are not new volumes when the list tracks individual novels.
        if numbers and re.search(r"\b(?:integrale|omnibus|trilogie|trilogy|coffret|boxed set)\b", key):
            continue
        if (not key or key in known or (b.get("isbn") and b["isbn"] in codes)
                or (b["lang"], b.get("series_position")) in numbers):
            continue
        out.append(b)
        known.add(key)
        codes.add(b.get("isbn"))
    return out[:60]


async def discover(name, p, api_key=None):
    async with httpx.AsyncClient(timeout=10) as client:
        feeds = {"BnF": _bnf(client, name), "Google Livres": _google(client, name, api_key)}
        if series_names.key(name) in _PUBLISHER:
            feeds["Penguin Random House"] = _publisher(client, name)
        responses = await asyncio.gather(*feeds.values(), return_exceptions=True)
    successes = [r for r in responses if isinstance(r, list)]
    p["attempt"] = date.today().isoformat()
    p["feeds"] = [label for label, r in zip(feeds, responses) if isinstance(r, list)]
    if successes:
        p["checked"] = p["attempt"]
        p["suggestions"] = combine(p, [b for rows in successes for b in rows])
    return bool(successes)


def current(db, name, cached=None):
    from app.services.series_list import series_list
    entries = series_list(db, name=name)
    if not entries or not entries[0]["book_family"]:
        return None
    return bib.profile(name, entries[0]["items"], bib.profiles(db), cached)


async def check(name, manual=False):
    with get_db() as db:
        p = current(db, name)
        if not p or not p["managed"] or not due(p, manual):
            return True
        api_key = get_setting(db, "google_books_api_key")
    revision = bib.version(p)
    ok = await discover(name, p, api_key)
    # No write transaction spans the network. A concurrent edit wins.
    with get_db() as db:
        db.execute("BEGIN IMMEDIATE")
        if revision != bib.version(current(db, name)):
            return False
        p.pop("managed", None)
        bib.save(db, name, p)
    return ok
