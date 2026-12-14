"""An events run: the events a list page links, a page that shows one event at a time, then each call, report and
strategy already held, read once for the events it names.

Scripted pages and model answers only. The stand-in serves the event pages and the model's address, and raises on
any other, so a run that fetched a call, report or strategy source would fail.
"""

import datetime as dt
import json
import tomllib
from collections.abc import Mapping
from pathlib import Path

import httpx2
import pytest

from field_monitoring_pipeline.calls import run
from field_monitoring_pipeline.data import events as reader
from field_monitoring_pipeline.data.fetch import NO_RECORD, Fetched, one_event
from field_monitoring_pipeline.data.models import Event
from field_monitoring_pipeline.data.reading import ADDRESS
from field_monitoring_pipeline.data.record import read_card
from field_monitoring_pipeline.data.settings import EventPage, WatchList
from field_monitoring_pipeline.data.store import Saved, cards, edition_key, saved, store, store_answer, store_card
from field_monitoring_pipeline.data.store import edition as edition_of
from field_monitoring_pipeline.presentation.write import event_card
from tests.samples import (
    FETCHED,
    KEY,
    NONE,
    TOPIC_LIST,
    WATCH_LIST,
    Unscripted,
    empty,
    model_answer,
    opens_with,
    rows_from,
    rows_stored,
    scripted,
)

SITE = "https://example.org/"
LIST, SUMMIT = SITE + "events/", SITE + "summit/"
WEEK, FORUM, SOON = LIST + "open-data-week/", LIST + "past-forum/", LIST + "coming-soon/"
CALL = "https://eiti.org/call-for-proposals/plan"
EVENTS = f"""
[source.example-events]
name = "Example events"
url = "{LIST}"
how = "report-page"
kind = "events"
path = "/events/"
topics = ["civic-tech"]

[source.summit]
name = "Example Summit page"
url = "{SUMMIT}"
how = "event-page"
title = "Example Summit"
topics = ["civic-tech"]
"""
# The list names one event by its link's title attribute, and the others by their words.
LISTING = (
    b'<html><a href="/events/open-data-week/" title="Open Data Week 2027">Read more</a>'
    b'<a href="/events/past-forum/">Past forum</a><a href="/events/coming-soon/">Coming soon</a></html>'
)
RUNS = "Open Data Week runs on 12 March 2027."
HELD_ON = "The forum was held on 3 May 2026."
SUMMIT_ON = "The summit takes place on 1 June 2027."
NEXT_ON = "The next summit takes place on 7 June 2028."


def page(*sentences: str) -> bytes:
    return ("<html><body>" + "".join(f"<p>{each}</p>" for each in sentences) + "</body></html>").encode()


PAGES = {
    LIST: LISTING,
    WEEK: page(RUNS),
    FORUM: page(HELD_ON),
    SOON: page("Dates will follow."),
    SUMMIT: page(SUMMIT_ON),
}
REST = (
    "--end-not-stated --place-not-stated --organiser-not-stated "
    "--registration-not-stated --proposal-not-stated --summary-not-stated"
)


def line(date: str, quote: str) -> str:
    return f'fieldbook --type "conference" --start "{date}" --start-quote "{quote}" {REST}'


NO_START = f'fieldbook --type "conference" --start-not-stated {REST}'
HOST = "Example Trust will host a data journalism forum on 9 April 2027."
FOUND = f'fieldbook --title "Data journalism forum" --type "workshop or training" --start "2027-04-09" --start-quote "{HOST}" {REST}'
# The held call's page, which names an event; a held report and a held strategy, which name none.
CALLED = page("The trust announced its plans.", HOST)
REPORT, STRATEGY = SITE + "reports/annual/", SITE + "strategy/"
# The held report and the held strategy name no event.
NAMING_NONE = ("The annual report counts the year's grants.", "The strategy sets the trust's aims for five years.")
REPORTED, PLANNED = (page(sentence) for sentence in NAMING_NONE)
ANSWERS = {
    RUNS: line("2027-03-12", RUNS),
    HELD_ON: line("2026-05-03", HELD_ON),
    "Dates will follow.": NO_START,
    SUMMIT_ON: line("2027-06-01", SUMMIT_ON),
    NEXT_ON: line("2028-06-07", NEXT_ON),
}


def answer(content: str) -> str:
    # The model's scripted answer, by the instructions the request opens with and the text it holds.
    if content.startswith("You read one web page about an event"):
        scripted(content, *ANSWERS)
        [reply] = [reply for sentence, reply in ANSWERS.items() if sentence in content]
        return reply
    # A held document is read with the held instructions' own text.
    assert opens_with(content, reader.HELD)
    scripted(content, "The trust announced its plans.", *NAMING_NONE)
    return FOUND if "The trust announced its plans." in content else NONE


def service(asked: list[str], fetched: list[str], pages: Mapping[str, bytes | int] = PAGES) -> httpx2.Client:
    # A page given as a number answers with that status.
    def handler(request: httpx2.Request) -> httpx2.Response:
        if str(request.url) != ADDRESS:
            assert "Authorization" not in request.headers
            if request.method != "GET" or str(request.url) not in pages:
                raise Unscripted(str(request.url))
            fetched.append(str(request.url))
            match pages[str(request.url)]:
                case int(status):
                    return httpx2.Response(status, request=request)
                case content:
                    return httpx2.Response(200, content=content)
        assert request.headers["Authorization"] == f"Bearer {KEY}"
        asked.append(json.loads(request.read())["messages"][0]["content"])
        return model_answer(answer(asked[-1]))

    return httpx2.Client(transport=httpx2.MockTransport(handler))


@pytest.fixture
def lists(tmp_path: Path) -> tuple[Path, Path]:
    watch_list, topic_list = tmp_path / "sources.toml", tmp_path / "tags.toml"
    watch_list.write_text(WATCH_LIST + EVENTS, encoding="utf-8")
    topic_list.write_text(TOPIC_LIST, encoding="utf-8")
    return watch_list, topic_list


@pytest.fixture
def data(tmp_path: Path) -> Path:
    return held(tmp_path / "data")


def held(folder: Path) -> Path:
    # Three documents already held: a call's page that names an event, a report and a strategy.
    store(folder, "calls", "eiti", Fetched(CALL, CALL, "A call", NO_RECORD), CALLED, FETCHED)
    store(folder, "reports", "trust-reports", Fetched(REPORT, REPORT, "Annual report", NO_RECORD), REPORTED, FETCHED)
    strategy = Fetched(STRATEGY, STRATEGY, "Trust strategy", NO_RECORD)
    store(folder, "strategies", "trust-strategy", strategy, PLANNED, FETCHED)
    return folder


# The first row an events run writes: the log's rows before it are its header and the documents stored for these tests.
FIRST_ROW = rows_stored(held)
# The answers leave out how each event is held, which has no flag of its own, so it is noted last.
NOTES = (
    empty("end date", "place", "organiser", "deadline to register", "deadline to propose a session", "summary")
    + "; how it is held: empty, because the model's answer did not mention it"
)


def summit_page(data: Path) -> Saved:
    [item] = [item for item in saved(data, "events") if item.source == "summit"]
    return item


def made(data: Path) -> dict[str, Event]:
    return {event.identifier: event for event in (read_card("events", text) for _, text in cards(data, "events"))}


def test_an_events_run_cards_each_coming_event_and_ends_the_others_with_a_row(
    data: Path, lists: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    asked: list[str] = []
    fetched: list[str] = []
    with service(asked, fetched) as client:
        assert run("events", data, *lists, client, FETCHED, KEY) == 0
    # The list page's events are fetched once each; the one-event page once, its words kept with it.
    assert fetched == [LIST, WEEK, FORUM, SOON, SUMMIT]
    page_item = summit_page(data)
    edition = edition_key(SUMMIT, dt.date(2027, 6, 1))
    assert page_item.identifier.startswith(f"{SUMMIT}#")
    assert rows_from(data, FIRST_ROW) == [
        (WEEK, "event saved", ""),
        (FORUM, "event saved", ""),
        (SOON, "event saved", ""),
        ("", "successful", "3 events, 3 new, 0 failed"),
        (page_item.identifier, "event saved", ""),
        ("", "successful", "1 event, 1 new, 0 failed"),
        (SOON, "first answer", NO_START),
        (SOON, "no date stated", f"{empty('start date')}; {NOTES}"),
        (WEEK, "first answer", ANSWERS[RUNS]),
        (WEEK, "card written", NOTES),
        (FORUM, "first answer", ANSWERS[HELD_ON]),
        (FORUM, "ended", f"its last day, 2026-05-03, has passed; {NOTES}"),
        (page_item.identifier, "first answer", ANSWERS[SUMMIT_ON]),
        # The edition's card and its own row, keyed by the page's address and the edition's start, then the page's row.
        (edition, "card written", NOTES),
        (page_item.identifier, "edition carded", f"{edition}; {NOTES}"),
        (CALL, "first answer for events", FOUND),
        (f"{CALL}#events-1", "card written", NOTES),
        (CALL, "read for events", "1 found"),
        (REPORT, "first answer for events", NONE),
        (REPORT, "read for events", "0 found"),
        (STRATEGY, "first answer for events", NONE),
        (STRATEGY, "read for events", "0 found"),
    ]
    assert len(asked) == 7
    assert capsys.readouterr().out == (
        "Example events: 3 events, 3 new, 0 failed\n"
        "Example Summit page: 1 event, 1 new, 0 failed\n"
        "Read: 4 events, 2 cards written, 0 set aside, 1 ended, 1 no date stated, 0 edition already carded, "
        "0 failed\n"
        "Held documents: 3 read, 1 card written, 0 failed\n"
    )
    events = made(data)
    assert {identifier: (event.title, event.start.date) for identifier, event in events.items()} == {
        # The list event is named by its link's title attribute, not by its words.
        WEEK: ("Open Data Week 2027", dt.date(2027, 3, 12)),
        # The edition's card carries the edition's key as its identifier, and the name the watch list gives.
        edition: ("Example Summit", dt.date(2027, 6, 1)),
        f"{CALL}#events-1": ("Data journalism forum", dt.date(2027, 4, 9)),
    }
    assert [text for _, text in cards(data, "events")] == [event_card(event) for event in events.values()]
    assert not (data / "feed.xml").exists()
    # Run again: the one-event page is fetched again and is unchanged, so nothing is read or asked.
    before = len(rows_from(data, 0))
    fetched.clear()
    with service(asked, fetched) as client:
        assert run("events", data, *lists, client, FETCHED, KEY) == 0
    assert fetched == [LIST, SUMMIT]
    assert rows_from(data, before) == [
        ("", "nothing new", "3 events, 0 new, 0 failed"),
        ("", "nothing new", "1 event, 0 new, 0 failed"),
    ]
    assert len(asked) == 7


def first_run(data: Path, lists: tuple[Path, Path]) -> None:
    with service([], []) as client:
        assert run("events", data, *lists, client, FETCHED, KEY) == 0


def test_a_changed_page_that_shows_the_same_edition_writes_no_second_card(data: Path, lists: tuple[Path, Path]) -> None:
    first_run(data, lists)
    held = [text for _, text in cards(data, "events")]
    before = len(rows_from(data, 0))
    changed = PAGES | {SUMMIT: page("Registration is now open.", SUMMIT_ON)}
    with service([], [], changed) as client:
        assert run("events", data, *lists, client, FETCHED, KEY) == 0
    page_item = summit_page_changed(data)
    edition = edition_key(SUMMIT, dt.date(2027, 6, 1))
    assert [row for row in rows_from(data, before) if row[0] == page_item.identifier] == [
        (page_item.identifier, "event saved", ""),
        (page_item.identifier, "first answer", ANSWERS[SUMMIT_ON]),
        (page_item.identifier, "edition already carded", f"{edition}; {NOTES}"),
    ]
    assert [text for _, text in cards(data, "events")] == held


def summit_page_changed(data: Path) -> Saved:
    # The last of the one-event page's saved copies in the log's order: each change of its words is a copy of its own.
    return [item for item in saved(data, "events") if item.source == "summit"][-1]


def test_a_changed_page_that_shows_the_next_edition_writes_its_card(data: Path, lists: tuple[Path, Path]) -> None:
    first_run(data, lists)
    before = len(rows_from(data, 0))
    changed = PAGES | {SUMMIT: page(NEXT_ON)}
    with service([], [], changed) as client:
        assert run("events", data, *lists, client, FETCHED, KEY) == 0
    page_item = summit_page_changed(data)
    edition = edition_key(SUMMIT, dt.date(2028, 6, 7))
    assert [row for row in rows_from(data, before) if row[0] in {page_item.identifier, edition}] == [
        (page_item.identifier, "event saved", ""),
        (page_item.identifier, "first answer", ANSWERS[NEXT_ON]),
        (edition, "card written", NOTES),
        (page_item.identifier, "edition carded", f"{edition}; {NOTES}"),
    ]
    # Each edition keeps its own card.
    assert {event.start.date for event in made(data).values() if event.link == SUMMIT} == {
        dt.date(2027, 6, 1),
        dt.date(2028, 6, 7),
    }


def test_an_edition_whose_card_was_written_before_its_row_gets_that_row_and_no_second_card_after_a_stop(
    data: Path, lists: tuple[Path, Path]
) -> None:
    # The state a stop leaves: the page saved and its answer logged, then the edition's card, and no row after it.
    summit = PAGES[SUMMIT]
    source = WatchList.model_validate(tomllib.loads(lists[0].read_text(encoding="utf-8"))).routes("events")["summit"]
    assert isinstance(source, EventPage)
    with service([], []) as client:
        store(data, "events", "summit", one_event(source, client), summit, FETCHED)
    page_item = summit_page(data)
    store_answer(data, page_item, FETCHED, "first answer", ANSWERS[SUMMIT_ON])
    # The edition's card, as a whole run in another folder writes it.
    first_run(data.parent / "whole", lists)
    edition = edition_key(SUMMIT, dt.date(2027, 6, 1))
    [card] = [text for _, text in cards(data.parent / "whole", "events") if edition in text]
    store_card(data, "events", edition_of(page_item, dt.date(2027, 6, 1)), edition, card)
    before = len(rows_from(data, 0))
    with service([], []) as client:
        assert run("events", data, *lists, client, FETCHED, KEY) == 0
    # An own page's reading asks again; its edition's card is found written, so it gets its row and no second card.
    assert [row for row in rows_from(data, before) if row[0] in {edition, page_item.identifier}] == [
        (page_item.identifier, "first answer", ANSWERS[SUMMIT_ON]),
        (edition, "card written", NOTES),
        (page_item.identifier, "edition already carded", f"{edition}; {NOTES}"),
    ]
    assert [text for _, text in cards(data, "events") if edition in text] == [card]


def test_a_one_event_page_whose_event_has_passed_gets_one_ended_row_and_no_card(
    data: Path, lists: tuple[Path, Path]
) -> None:
    with service([], [], PAGES | {SUMMIT: page(HELD_ON)}) as client:
        assert run("events", data, *lists, client, FETCHED, KEY) == 0
    page_item = summit_page(data)
    assert [row for row in rows_from(data, FIRST_ROW) if row[0].startswith(SUMMIT)] == [
        (page_item.identifier, "event saved", ""),
        (page_item.identifier, "first answer", ANSWERS[HELD_ON]),
        (page_item.identifier, "ended", f"its last day, 2026-05-03, has passed; {NOTES}"),
    ]
    assert not [event for event in made(data).values() if event.link == SUMMIT]


def test_a_one_event_page_that_states_no_date_is_read_again_when_its_words_change(
    data: Path, lists: tuple[Path, Path]
) -> None:
    with service([], [], PAGES | {SUMMIT: page("Dates will follow.")}) as client:
        assert run("events", data, *lists, client, FETCHED, KEY) == 0
    waiting = summit_page(data)
    assert [row[1] for row in rows_from(data, FIRST_ROW) if row[0] == waiting.identifier] == [
        "event saved",
        "first answer",
        "no date stated",
    ]
    before = len(rows_from(data, 0))
    with service([], []) as client:
        assert run("events", data, *lists, client, FETCHED, KEY) == 0
    page_item = summit_page_changed(data)
    edition = edition_key(SUMMIT, dt.date(2027, 6, 1))
    assert [row[:2] for row in rows_from(data, before) if row[0] in {page_item.identifier, edition}] == [
        (page_item.identifier, "event saved"),
        (page_item.identifier, "first answer"),
        (edition, "card written"),
        (page_item.identifier, "edition carded"),
    ]


def test_a_one_event_page_that_fails_to_download_fails_its_source_and_the_others_are_read(
    data: Path, lists: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    with service([], [], PAGES | {SUMMIT: 500}) as client:
        assert run("events", data, *lists, client, FETCHED, KEY) == 1
    reason = "httpx2.HTTPStatusError: Server error '500 Internal Server Error' for url 'https://example.org/summit/'"
    written = rows_from(data, FIRST_ROW)
    [summit] = [row for row in written if row[1] == "failed"]
    assert (summit[0], summit[2].split("\n")[0]) == ("", reason)
    assert not [item for item in saved(data, "events") if item.source == "summit"]
    # The list page's events are still read.
    assert (WEEK, "card written", NOTES) in written
    assert f"Example Summit page: {reason}\n" in capsys.readouterr().out
