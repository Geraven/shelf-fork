"""Tests for app.services.bnf — BnF SRU UNIMARC metadata client.

The XML fixtures are real catalogue.bnf.fr responses."""

from pathlib import Path
from unittest.mock import AsyncMock

import httpx
import pytest
import respx

from app.services import bnf, browse_counts, scan_outcome

FIXTURES = Path(__file__).parent / "fixtures"
URL = "https://catalogue.bnf.fr/api/SRU"


def _fixture(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


@pytest.fixture(autouse=True)
def no_pacing(monkeypatch):
    acquire = AsyncMock()
    monkeypatch.setattr(bnf.outbound, "acquire", acquire)
    return acquire


async def _lookup(isbn: str):
    async with httpx.AsyncClient() as client:
        return await bnf.lookup(isbn, client)


class TestBnfLookup:
    @respx.mock
    @pytest.mark.asyncio
    async def test_full_record(self, no_pacing):
        route = respx.get(URL).mock(
            return_value=httpx.Response(200, text=_fixture("bnf_sru_9782253164074.xml"))
        )
        result = await _lookup("9782253164074")

        no_pacing.assert_awaited_once_with("catalogue.bnf.fr")
        assert route.calls.last.request.url.params["query"] == 'bib.isbn adj "9782253164074"'
        assert result.outcome == "found"
        assert result.provider == "bnf"
        meta = result.payload
        assert meta["title"] == "Le ver à soie"
        # 200 $e is the subtitle; 200 $b "Texte imprimé" must not leak in.
        assert meta["subtitle"] == "roman"
        # 700 $4 070 is the author; 702 $4 730 is the translator and is dropped.
        assert meta["authors"] == "Robert Galbraith"
        assert meta["publisher"] == "Librairie générale française"
        assert meta["publish_year"] == 2015  # 210 $d "DL 2015"
        assert meta["page_count"] == 687  # "1 vol. (687 p.)", not the leading 1
        assert meta["language"] == "fr"
        assert "series" not in meta

    @respx.mock
    @pytest.mark.asyncio
    async def test_record_without_subtitle(self):
        respx.get(URL).mock(
            return_value=httpx.Response(200, text=_fixture("bnf_sru_9782073126504.xml"))
        )
        meta = (await _lookup("9782073126504")).payload
        assert meta["title"] == "Rat island"
        assert "subtitle" not in meta
        assert meta["authors"] == "Jo Nesbø"
        assert meta["page_count"] == 435
        assert meta["language"] == "fr"

    @respx.mock
    @pytest.mark.asyncio
    async def test_third_fixture(self):
        respx.get(URL).mock(
            return_value=httpx.Response(200, text=_fixture("bnf_sru_9782253259732.xml"))
        )
        meta = (await _lookup("9782253259732")).payload
        assert meta["title"] == "Un peu, beaucoup, à la folie"
        assert meta["authors"] == "Liane Moriarty"
        assert meta["page_count"] == 619

    @respx.mock
    @pytest.mark.asyncio
    async def test_miss_is_no_match(self):
        respx.get(URL).mock(return_value=httpx.Response(200, text=_fixture("bnf_sru_miss.xml")))
        result = await _lookup("9782000000002")
        assert result.outcome == "no_match"
        assert result.provider == "bnf"

    @respx.mock
    @pytest.mark.asyncio
    async def test_429_is_rate_limited(self):
        respx.get(URL).mock(return_value=httpx.Response(429))
        assert (await _lookup("9782253164074")).outcome == "rate_limited"

    @respx.mock
    @pytest.mark.asyncio
    async def test_server_error_is_not_found_not_an_exception(self):
        respx.get(URL).mock(return_value=httpx.Response(500))
        assert (await _lookup("9782253164074")).outcome != "found"

    @respx.mock
    @pytest.mark.asyncio
    async def test_transport_failure(self):
        respx.get(URL).mock(side_effect=httpx.ConnectError("boom"))
        assert (await _lookup("9782253164074")).outcome == "transport_failed"

    @respx.mock
    @pytest.mark.asyncio
    async def test_malformed_xml_is_no_match(self):
        respx.get(URL).mock(return_value=httpx.Response(200, text="<not xml"))
        assert (await _lookup("9782253164074")).outcome == "no_match"


def _record(*datafields: str) -> bnf.ET.Element:
    body = "".join(datafields)
    return bnf.ET.fromstring(
        f'<mxc:record xmlns:mxc="{bnf.MXC_NS}" format="UNIMARC">{body}</mxc:record>'
    )


def _df(tag: str, **subs: str) -> str:
    inner = "".join(f'<mxc:subfield code="{c}">{v}</mxc:subfield>' for c, v in subs.items())
    return f'<mxc:datafield tag="{tag}" ind1=" " ind2=" ">{inner}</mxc:datafield>'


class TestParseRecord:

    def test_numbered_component_retains_the_volume_title_and_series(self):
        record = _record(_df("200", a="Chroniques", h="Tome 3", i="Les Étoiles"),
                         _df("461", t="Collection générale"))
        metadata = bnf._parse_record(record)
        assert metadata["title"] == "Les Étoiles"
        assert metadata["series_name"] == "Collection générale — Chroniques"
        assert metadata["series_position"] == 3

    def test_title_shared_by_two_parts_preserves_the_part_and_numbered_series(self):
        record = _record(_df("200", a="L’Énigme", h="2de partie"),
                         _df("461", t="Chroniques", v="2"))
        metadata = bnf._parse_record(record)
        assert metadata["title"] == "L’Énigme — 2de partie"
        assert metadata["series_name"] == "Chroniques"
        assert metadata["series_position"] == 2


    @pytest.mark.parametrize("heading,position", [("7", 7), ("II", 2)])
    def test_number_only_title_field_agrees_with_the_series_link(self, heading, position):
        record = _record(_df("200", a="Chroniques", h=heading, i="Les Étoiles"),
                         _df("461", t="Chroniques", v=str(position)))
        metadata = bnf._parse_record(record)
        assert metadata["title"] == "Les Étoiles"
        assert (metadata["series_name"], metadata["series_position"]) == ("Chroniques", position)

    def test_local_part_and_series_number_are_independent(self):
        record = _record(_df("200", a="L’Énigme", h="2"),
                         _df("225", a="Chroniques", v="livre 3"),
                         _df("461", t="Chroniques", v="3"))
        metadata = bnf._parse_record(record)
        assert metadata["title"] == "L’Énigme — Partie 2"
        assert metadata["series_position"] == 3
        assert metadata["series_label"] == "3 (partie 2)"

    def test_bare_title_number_without_corroboration_does_not_change_title(self):
        record = _record(_df("200", a="Chroniques", h="2", i="Les Étoiles"),
                         _df("461", t="Une collection", v="7"))
        metadata = bnf._parse_record(record)
        assert metadata == {"title": "Chroniques"}


    def test_graphic_genre_and_script_drawing_credits_identify_comic_editions(self):
        language = _df("101", a="fre").replace('ind1=" "', 'ind1="0"')
        bd = _record(_df("200", a="Une aventure"), _df("105", a="    t   00|a|"), language)
        assert bnf._parse_record(bd)["media_type_hint"] == "comic"
        assert bnf._parse_record(bd)["book_category_tag"] == "BD"

        comic = _record(_df("200", a="Une aventure", f="scénario, A. Auteur", g="dessins, B. Auteur"))
        assert bnf._parse_record(comic)["media_type_hint"] == "comic"

    def test_manga_genre_takes_priority_and_comic_as_subject_is_not_genre(self):
        manga = _record(_df("200", a="Une aventure"), _df("608", a="Mangas"), _df("105", a="||||t   00|a|"))
        assert bnf._parse_record(manga)["media_type_hint"] == "manga"
        novel = _record(_df("200", a="Un roman", g="illustrations d’A. Auteur"),
                        _df("606", a="Bandes dessinées"), _df("608", a="Romans"))
        assert "media_type_hint" not in bnf._parse_record(novel)

    def test_no_title_is_none(self):
        assert bnf._parse_record(_record(_df("210", c="Gallimard"))) is None

    def test_statement_of_responsibility_when_no_personal_name(self):
        meta = bnf._parse_record(_record(_df("200", a="Titre", f="Anonyme")))
        assert meta["authors"] == "Anonyme"

    def test_translator_alone_does_not_become_author(self):
        meta = bnf._parse_record(
            _record(_df("200", a="Titre"), _df("702", a="Vidal", b="Florianne", **{"4": "730"}))
        )
        assert "authors" not in meta

    def test_702_without_relator_is_not_trusted_but_701_is(self):
        meta = bnf._parse_record(
            _record(
                _df("200", a="Titre"),
                _df("701", a="Goscinny", b="René"),
                _df("702", a="Uderzo", b="Albert"),
            )
        )
        assert meta["authors"] == "René Goscinny"

    def test_co_authors_are_kept_in_order_and_deduplicated(self):
        meta = bnf._parse_record(
            _record(
                _df("200", a="Titre"),
                _df("700", a="Pennac", b="Daniel", **{"4": "070"}),
                _df("701", a="Pennac", b="Daniel", **{"4": "070"}),
                _df("701", a="Hugo", b="Victor", **{"4": "070"}),
            )
        )
        assert meta["authors"] == "Daniel Pennac, Victor Hugo"

    @pytest.mark.parametrize(
        "raw,pages",
        [
            ("1 vol. (687 p.)", 687),
            ("1 vol. (XII-300 p.)", 300),
            ("128 pages", 128),
            ("1 disque", None),
        ],
    )
    def test_page_count(self, raw, pages):
        meta = bnf._parse_record(_record(_df("200", a="T"), _df("215", a=raw)))
        assert meta.get("page_count") == pages

    def test_isbn10_from_hyphenated_010(self):
        meta = bnf._parse_record(_record(_df("200", a="T"), _df("010", a="2-07-036822-X")))
        assert meta["isbn10"] == "207036822X"


def test_labels():
    assert scan_outcome.PROVIDER_LABELS["bnf"] == "BnF"
    assert browse_counts.SOURCE_LABELS["bnf"] == "BnF"
