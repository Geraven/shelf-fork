"""Exact-edition metadata from the Abes Sudoc ISBN index and UNIMARC records."""

import logging
import re
import xml.etree.ElementTree as ET

import httpx

from app.services import authors, bib_normalize, bnf, isbn, outbound, provider_result

BASE_URL = "https://www.sudoc.fr"
_PPN = re.compile(r"[0-9]{8}[0-9X]")
_MAX_RECORDS = 4
logger = logging.getLogger(__name__)


async def _xml(url, client):
    try:
        response, body = await outbound.fetch_capped(
            client, url, max_bytes=256 * 1024, retries=0,
        )
    except httpx.HTTPError:
        return None, provider_result.transport_failed("sudoc")
    failure = provider_result.classify_response("sudoc", response)
    if failure is not None:
        return None, failure
    try:
        return ET.fromstring(body), None
    except ET.ParseError:
        return None, provider_result.no_match("sudoc", status=response.status_code)


def _record_data(record, code):
    identifiers = {}
    for tag in ("010", "073"):
        for field in bnf._datafields(record, tag):
            pair = isbn.canonical_isbn_pair(bnf._subfield(field, "a") or "")
            if pair:
                years = identifiers.setdefault(pair[0], set())
                for detail in field.findall("{*}subfield[@code='b']"):
                    year = bib_normalize.first_year(detail.text or "")
                    if year:
                        years.add(year)
    if code not in identifiers:
        return None

    metadata = bnf._parse_record(record)
    if not metadata:
        return None
    # The first ISBN in a shared notice can belong to another printing or a set.
    metadata.pop("isbn10", None)
    metadata.pop("publish_year", None)
    years = identifiers[code]
    publication = [f for f in bnf._datafields(record, "214")
                   if f.get("ind2", "0") in ("0", " ", "")] or bnf._datafields(record, "210")
    if publication:
        publisher = bnf._subfield(publication[0], "c")
        if publisher:
            metadata["publisher"] = publisher
        if not years and len(identifiers) == 1:
            years = {year for field in publication
                     if (year := bib_normalize.first_year(bnf._subfield(field, "d") or ""))}
    if len(years) == 1:
        metadata["publish_year"] = next(iter(years))

    part = bnf._subfield(bnf._datafields(record, "200")[0], "i")
    if part and part != metadata["title"]:
        metadata.setdefault("subtitle", part)
        metadata["part_title"] = part
    return metadata, len(identifiers)


async def lookup(code: str, client: httpx.AsyncClient, *, exact_isbn=False) -> provider_result.ProviderResult:
    """Resolve the ISBN, then independently verify it in each candidate record."""
    pair = isbn.canonical_isbn_pair(code)
    if pair is None:
        return provider_result.no_match("sudoc")
    code = pair[0]
    identifiers = ",".join(value for value in pair if value)
    index, failure = await _xml(f"{BASE_URL}/services/isbn2ppn/{identifiers}", client)
    if failure is not None:
        return failure

    ppns = dict.fromkeys(
        text for query in index.findall("./query")
        for category in ("result", "resultNoHolding")
        for node in query.findall(f"./{category}/ppn")
        if (text := (node.text or "").strip()) and _PPN.fullmatch(text)
    )
    candidates = []
    failures = []
    for ppn in list(ppns)[:_MAX_RECORDS]:
        record, failure = await _xml(f"{BASE_URL}/{ppn}.xml", client)
        if failure is not None:
            failures.append(failure)
            continue
        data = _record_data(record, code)
        if data and (not exact_isbn or data[1] == 1):
            metadata, isbn_count = data
            candidates.append((isbn_count, ppn, metadata))

    if not candidates:
        return provider_result.combine(failures, provider="sudoc") if failures else provider_result.no_match("sudoc")
    if exact_isbn and len(candidates) != 1:
        return provider_result.no_match("sudoc")
    titles = {tuple(authors.normalize(metadata["title"])) for _, _, metadata in candidates}
    parts = {tuple(authors.normalize(metadata["part_title"])) for _, _, metadata in candidates
             if metadata.get("part_title")}
    if len(titles) != 1 or len(parts) > 1:
        return provider_result.no_match("sudoc")
    _, ppn, metadata = min(candidates, key=lambda match: match[0])
    if len({record.get("publish_year") for _, _, record in candidates}) > 1:
        metadata.pop("publish_year", None)
    logger.info("Sudoc/Abes: bibliographic record %s retrieved for ISBN %s", ppn, code)
    return provider_result.found("sudoc", metadata)
