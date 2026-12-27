"""Last resort for Verify only. No prices or catalogue writes."""
import asyncio
import json
import re

import httpx

_ORIGIN = "https://www.librairieclub.be"


def parse_book(page, code):
    for block in re.findall(r'<script[^>]+application/ld\+json[^>]*>(.*?)</script>', page, re.S | re.I):
        try:
            book = json.loads(block)
        except (ValueError, RecursionError):
            continue
        if not isinstance(book, dict) or book.get("@type") != "Book":
            continue
        edition = book.get("workExample")
        if not isinstance(edition, dict) or edition.get("isbn") != code:
            continue
        if edition.get("bookFormat") not in ("http://schema.org/Book", "https://schema.org/Book"):
            continue
        title = edition.get("name")
        if not isinstance(title, str) or not title.strip():
            continue
        people = book.get("author")
        names = [a["name"] for a in people if isinstance(a, dict)
                 and isinstance(a.get("name"), str)] if isinstance(people, list) else []
        return {"title": title.strip()[:300], "authors": ", ".join(names)[:300]}
    return None


async def lookup(client, code):
    if not re.fullmatch(r"97[89][0-9]{10}", code):
        return None
    url = httpx.URL(f"{_ORIGIN}/p/-{code}")
    try:
        async with asyncio.timeout(4):
            for _ in range(2):
                async with client.stream("GET", url, follow_redirects=False) as response:
                    if response.is_redirect:
                        url = url.join(response.headers.get("location", ""))
                        if not str(url).startswith(_ORIGIN + "/p/") or not url.path.endswith(code):
                            return None
                        continue
                    if response.status_code != 200:
                        return None
                    page = bytearray()
                    async for chunk in response.aiter_bytes():
                        page.extend(chunk)
                        if len(page) > 1_000_000:
                            return None
                    return parse_book(page.decode("utf-8", "replace"), code)
    except (TimeoutError, httpx.HTTPError, httpx.InvalidURL):
        return None
    return None
