from unittest.mock import AsyncMock

import httpx
import pytest

from app.routers import items_common
from app.services import bnf, googlebooks, hardcover, openlibrary, outbound, provider_result, sudoc


ISBN = "9782302000513"
INDEX = """
<sudoc><query><result><ppn>111111111</ppn><ppn>222222222</ppn><ppn>333333333</ppn></result>
</query></sudoc>
"""


def notice(isbn, title="Histoires trolles", extra="", imprint="DL 2007"):
    return f"""
    <record xmlns="http://www.loc.gov/MARC21/slim">
      <datafield tag="010"><subfield code="a">{isbn}</subfield></datafield>
      {extra}
      <datafield tag="200"><subfield code="a">Trolls de Troy</subfield>
        <subfield code="h">Tome 1</subfield><subfield code="i">{title}</subfield></datafield>
      <datafield tag="214"><subfield code="c">Soleil</subfield><subfield code="d">{imprint}</subfield></datafield>
      <datafield tag="101"><subfield code="a">fre</subfield></datafield>
      <datafield tag="700"><subfield code="a">Arleston</subfield>
        <subfield code="b">Christophe</subfield><subfield code="4">070</subfield></datafield>
    </record>
    """


@pytest.mark.asyncio
async def test_sudoc_verifies_notice_isbn_and_omits_uncertain_year(monkeypatch):
    collection = '<datafield tag="073"><subfield code="a">9782302016309</subfield></datafield>'
    documents = {
        f"/services/isbn2ppn/{ISBN},230200051X": INDEX,
        "/111111111.xml": notice("9782302016309", title="Coffret"),
        "/222222222.xml": notice("978-2-30200-051-3", extra=collection),
        "/333333333.xml": notice("230200051X", imprint="2011"),
    }

    def respond(request):
        assert request.url.host == "www.sudoc.fr"
        return httpx.Response(200, text=documents[request.url.path])

    monkeypatch.setattr(outbound, "acquire", AsyncMock())
    async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
        result = await sudoc.lookup(ISBN, client)
        assert result.found
        assert result.payload["title"] == "Histoires trolles"
        assert (result.payload["series_name"], result.payload["series_position"]) == ("Trolls de Troy", 1)
        assert result.payload["authors"] == "Christophe Arleston"
        assert result.payload["publisher"] == "Soleil"
        assert result.payload["language"] == "fr"
        assert "publish_year" not in result.payload
        assert "series_total" not in result.payload
        documents["/333333333.xml"] = notice(ISBN, title="Un autre tome")
        assert (await sudoc.lookup(ISBN, client)).outcome == "no_match"
        documents["/222222222.xml"] = notice("9782302016309")
        documents["/333333333.xml"] = notice("9782302016309")
        miss = await sudoc.lookup(ISBN, client)
        assert miss.outcome == "no_match"


@pytest.mark.asyncio
async def test_sudoc_fills_french_isbn_miss_without_hardcover_enrichment(monkeypatch):
    monkeypatch.setattr(bnf, "lookup", AsyncMock(return_value=provider_result.no_match("bnf")))
    meta = {"title": "Histoires trolles", "authors": "Christophe Arleston"}
    finder = AsyncMock(return_value=provider_result.found("sudoc", meta))
    monkeypatch.setattr(sudoc, "lookup", finder)
    ol = AsyncMock()
    hc = AsyncMock()
    google = AsyncMock()
    monkeypatch.setattr(openlibrary, "lookup", ol)
    monkeypatch.setattr(hardcover, "lookup_by_isbn", hc)
    monkeypatch.setattr(googlebooks, "lookup", google)
    async with httpx.AsyncClient() as client:
        metadata, source, hc_ids, outcome = await items_common._lookup_metadata(ISBN, "token", client)
    assert (metadata, source, hc_ids, outcome.found) == (meta, "sudoc", {}, True)
    finder.assert_awaited_once()
    ol.assert_not_awaited()
    hc.assert_not_awaited()
    google.assert_not_awaited()
