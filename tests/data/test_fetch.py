import datetime as dt
import json
import re
import tomllib
from typing import get_args

import httpx2
import pytest

from field_monitoring_pipeline.data import fetch as fetching
from field_monitoring_pipeline.data.fetch import NO_RECORD, Fetched, fetch, fetch_page, new_client, search_eu
from field_monitoring_pipeline.data.models import Paged
from field_monitoring_pipeline.data.settings import EitiPage, EuSearch, Link, Links, WatchList
from field_monitoring_pipeline.data.tags import read_topic_list
from tests.samples import REPLIES, ROOT, STUDY, URL, VIEWS, Unscripted

TODAY = dt.date(2026, 9, 27)
EITI = EitiPage(name="EITI", url="https://eiti.org/consultancy-opportunities", how="eiti-page")
EITI_LIST = (REPLIES / "eiti_list.html").read_text(encoding="utf-8")
# The current list of the hand-made page with its three rows taken out and its empty mark put in.
EMPTY_LIST = EITI_LIST.replace(
    EITI_LIST[EITI_LIST.index('<div class="c-listing__items ">') : EITI_LIST.index("<!-- end of current -->")],
    '<div class="c-listing__empty o-content-from-editor"><h3 class="c-listing__empty-title">No results found</h3></div>',
)


def eu(*words: str) -> EuSearch:
    return EuSearch(name="EU Funding and Tenders Portal", url=URL, how="eu-search", words=words)


def site(page: str, seen: list[str] | None = None) -> httpx2.Client:
    # EITI's list page, at its own address only.
    def handler(request: httpx2.Request) -> httpx2.Response:
        if seen is not None:
            seen.append(str(request.url))
        if str(request.url) != EITI.url:
            raise Unscripted(str(request.url))
        return httpx2.Response(200, content=page.encode())

    return httpx2.Client(transport=httpx2.MockTransport(handler))


def replay(files: dict[tuple[str, str], str], seen: list[httpx2.Request] | None = None) -> httpx2.Client:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if seen is not None:
            seen.append(request)
        name = files[request.url.params["text"], request.url.params["pageNumber"]]
        return httpx2.Response(200, content=(REPLIES / name).read_bytes())

    return httpx2.Client(transport=httpx2.MockTransport(handler))


def test_the_real_watch_list_reads_into_its_typed_entries_and_its_topics_are_on_the_real_topic_list() -> None:
    # The watch list is data CLI edits, so the test holds its shape and not its sources.
    watch = WatchList.model_validate(tomllib.loads((ROOT / "config" / "sources.toml").read_text(encoding="utf-8")))
    assert watch.source
    # A funder names no topics: only the sources read by a route do.
    named = tuple(
        topic for kind in get_args(Paged.__value__) for source in watch.routes(kind).values() for topic in source.topics
    )
    read_topic_list(ROOT / "config" / "tags.toml", named)


def test_eiti_s_reader_returns_each_current_call_once_by_its_full_address() -> None:
    seen: list[str] = []
    with site(EITI_LIST, seen) as client:
        calls = fetch(EITI, client, TODAY)
    assert seen == [EITI.url]
    assert calls == [
        Fetched(VIEWS, VIEWS, "Example 2027 EITI Validation: call for views on stakeholder engagement", NO_RECORD),
        Fetched(STUDY, STUDY, "Consultancy opportunity: an example study", NO_RECORD),
    ]


def test_eiti_s_empty_list_gives_no_calls() -> None:
    with site(EMPTY_LIST) as client:
        assert fetch(EITI, client, TODAY) == []


@pytest.mark.parametrize("tag", [pytest.param("<br>", id="open"), pytest.param("<br/>", id="self-closing")])
def test_a_line_break_at_the_start_of_each_heading_keeps_every_call_and_its_title_whole(tag: str) -> None:
    with site(EITI_LIST.replace('"c-card__heading">', f'"c-card__heading">{tag}')) as client:
        calls = fetch(EITI, client, TODAY)
    assert [(call.link, call.title) for call in calls] == [
        (VIEWS, "Example 2027 EITI Validation: call for views on stakeholder engagement"),
        (STUDY, "Consultancy opportunity: an example study"),
    ]


@pytest.mark.parametrize(
    ("page", "found"),
    [
        pytest.param(
            "<html><main><h1>Just a moment...</h1></main></html>",
            "the page must hold exactly one list of current calls; it holds 0",
            id="not the list",
        ),
        pytest.param(
            EITI_LIST.replace("view-id-past_offers", "view-id-offers"),
            "the page must hold exactly one list of current calls; it holds 2",
            id="two lists",
        ),
        pytest.param(
            EMPTY_LIST.replace("c-listing__empty ", "c-listing__nothing "),
            "the list of current calls must hold calls or its empty mark, not both; it holds neither",
            id="neither",
        ),
        pytest.param(
            EITI_LIST.replace("<!-- end of current -->", '<div class="c-listing__empty">No results found</div>'),
            "the list of current calls must hold calls or its empty mark, not both; it holds both",
            id="calls and the empty mark",
        ),
        pytest.param(
            EITI_LIST.replace('href="/call-for-proposals/example-consultancy"', 'href="/news/example"'),
            "a current call must have exactly one title and a link under /call-for-proposals/; one has 1 and links to '/news/example'",
            id="a link elsewhere",
        ),
        pytest.param(
            EITI_LIST.replace('href="/call-for-proposals/example-consultancy"', 'href="/offers/example-consultancy"'),
            "a current call must have exactly one title and a link under /call-for-proposals/; one has 1 and links to '/offers/example-consultancy'",
            id="the old address",
        ),
        pytest.param(
            EITI_LIST.replace('class="c-card__heading"', 'class="c-card__head"', 1),
            "one has 0 and links to '/call-for-proposals/example-2027-call-for-views'",
            id="a card with no heading",
        ),
        pytest.param(
            EITI_LIST.replace(
                '<div class="c-card__meta">19 Oct 2026</div>', '<div class="c-card__heading"><span>Again</span></div>'
            ),
            "one has 2 and links to '/call-for-proposals/example-consultancy'",
            id="a card with two headings",
        ),
    ],
)
def test_a_page_that_is_not_eiti_s_list_raises_naming_what_it_found(page: str, found: str) -> None:
    with site(page) as client, pytest.raises(ValueError, match=re.escape(found)):
        fetch(EITI, client, TODAY)


def test_eiti_s_list_page_must_be_utf_8() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=EITI_LIST.replace("Example", "Exemplé").encode("latin-1"))

    with httpx2.Client(transport=httpx2.MockTransport(handler)) as client, pytest.raises(UnicodeDecodeError):
        fetch(EITI, client, TODAY)


def test_eiti_s_list_refused_raises_its_status() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(403, content=b"<html><main><h1>Just a moment...</h1></main></html>")

    with (
        httpx2.Client(transport=httpx2.MockTransport(handler)) as client,
        pytest.raises(httpx2.HTTPStatusError, match="403"),
    ):
        fetch(EITI, client, TODAY)


def test_the_fetch_takes_the_reader_of_the_source_s_route() -> None:
    files = {("democracy", "1"): "democracy.json"}
    with replay(files) as client:
        assert fetch(eu("democracy"), client, TODAY) == search_eu(eu("democracy"), client, TODAY)


def test_one_call_per_identifier() -> None:
    files = {("democracy", "1"): "democracy.json", ('"civil society"', "1"): "civil_society.json"}
    with replay(files) as client:
        calls = search_eu(eu("democracy", '"civil society"'), client, TODAY)
    identifiers = [c.identifier for c in calls]
    assert identifiers.count("HORIZON-CL2-2027-01-HERITAGE-06") == 1


def test_each_call_carries_its_title() -> None:
    with replay({("digital", "1"): "digital_page_1.json", ("digital", "2"): "digital_page_2.json"}) as client:
        calls = search_eu(eu("digital"), client, TODAY)
    assert [c.title for c in calls] == [
        "Digital Investigations",
        "Additional activities for the European Partnership of Agriculture of Data",
    ]


# A call in two stages closes after its first deadline, 2027-05-04 here, as its card and the page say.
@pytest.mark.parametrize(
    ("today", "kept"),
    [
        (dt.date(2027, 5, 4), ["HORIZON-CL2-2027-01-HERITAGE-06", "HORIZON-CL2-2027-02-DEMOCRACY-09-two-stage"]),
        (dt.date(2027, 5, 5), ["HORIZON-CL2-2027-01-HERITAGE-06"]),
        (dt.date(2027, 9, 23), ["HORIZON-CL2-2027-01-HERITAGE-06"]),
        (dt.date(2027, 9, 24), []),
    ],
)
def test_closed_calls_are_left_out(today: dt.date, kept: list[str]) -> None:
    files = {("democracy", "1"): "democracy.json", ('"civil society"', "1"): "civil_society.json"}
    with replay(files) as client:
        calls = search_eu(eu("democracy", '"civil society"'), client, today)
    assert sorted(c.identifier for c in calls) == kept


def test_every_page_is_read() -> None:
    files = {("digital", "1"): "digital_page_1.json", ("digital", "2"): "digital_page_2.json"}
    with replay(files) as client:
        calls = search_eu(eu("digital"), client, TODAY)
    assert [c.identifier for c in calls] == ["ISF-2026-TF2-AG-CYBER-DIGITAL", "HORIZON-CL6-2026-04-GOVERNANCE-01"]
    assert [c.record for c in calls] == [
        json.loads((REPLIES / name).read_bytes())["results"][0] for name in files.values()
    ]


def test_request_is_right() -> None:
    seen: list[httpx2.Request] = []
    with replay({("democracy", "1"): "democracy.json"}, seen) as client:
        search_eu(eu("democracy"), client, TODAY)
    body = seen[0].read()
    assert seen[0].url.params["apiKey"] == "SEDIA"
    assert b'name="query"' in body
    assert b'"type": ["1"]' in body
    assert b'"status": ["31094501", "31094502"]' in body
    assert b'name="languages"' in body
    assert b'["en"]' in body


def item(link: str) -> Fetched:
    # An item whose route gave no page, so its page is fetched at its link.
    return Fetched(link, link, None, NO_RECORD)


def test_page_is_kept_whole() -> None:
    link = "https://example.org/calls/one"
    page = (REPLIES / "page.html").read_bytes()

    asked: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        asked.append(str(request.url))
        return httpx2.Response(200, content=page)

    with httpx2.Client(transport=httpx2.MockTransport(handler)) as client:
        fetched = fetch_page(eu(), item(link), client)
    assert fetched == page
    assert asked == [link]


def test_the_client_names_itself_and_waits_thirty_seconds(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("NO_PROXY", "*")
    with new_client() as client:
        assert (
            client.headers["User-Agent"] == "Fieldbook (https://github.com/civicliteracies/field-monitoring-pipeline)"
        )
        assert client.timeout == httpx2.Timeout(30)
        assert not client.follow_redirects


def test_a_redirect_stops_the_fetch_of_a_call_s_page() -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(301, headers={"Location": "https://example.org/gone"})

    with httpx2.Client(transport=httpx2.MockTransport(handler)) as client, pytest.raises(httpx2.HTTPStatusError):
        fetch_page(eu(), item("https://example.org/calls/one"), client)


def test_a_file_listed_by_its_address_is_read_where_its_site_forwards_it() -> None:
    listed = "https://example.org/download/strategy"
    moved = "https://example.org/uploads/strategy.pdf"
    asked: list[str] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        asked.append(str(request.url))
        if str(request.url) == listed:
            return httpx2.Response(302, headers={"Location": moved})
        return httpx2.Response(200, content=b"%PDF-1.7 the file")

    links = Links(name="Links", url=listed, how="report-links", kind="strategies", links=(Link(url=listed),))
    with httpx2.Client(transport=httpx2.MockTransport(handler)) as client:
        assert fetch_page(links, item(listed), client) == b"%PDF-1.7 the file"
    assert asked == [listed, moved]


def sized(size: int) -> httpx2.Client:
    def handler(request: httpx2.Request) -> httpx2.Response:
        return httpx2.Response(200, content=b"x" * size)

    return httpx2.Client(transport=httpx2.MockTransport(handler))


def test_a_page_of_the_largest_size_github_keeps_comes_back_whole(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetching, "LARGEST", 4)
    with sized(4) as client:
        assert fetch_page(eu(), item("https://example.org/calls/one"), client) == b"xxxx"


def test_a_page_larger_than_github_keeps_is_refused_naming_its_size(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(fetching, "LARGEST", 4)
    with sized(5) as client, pytest.raises(fetching.TooLargeError, match="5 bytes"):
        fetch_page(eu(), item("https://example.org/calls/one"), client)
