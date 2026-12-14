"""The events' reader: one stored event page into an event, or into the end that gives it no card, and the events
a held document names; and an event's card."""

import datetime as dt
import re
from pathlib import Path
from typing import get_args

import pytest
from pydantic import ValidationError

from field_monitoring_pipeline.data import events, reading
from field_monitoring_pipeline.data.events import (
    ALONE,
    HELD,
    HELD_QUOTED,
    INSTRUCTIONS,
    QUOTED,
    Ended,
    Ending,
    NoDate,
    prepare,
    prepare_held,
    subject,
)
from field_monitoring_pipeline.data.models import (
    Attendance,
    Event,
    EventInstructions,
    EventType,
    Opening,
    Quoted,
    Topic,
)
from field_monitoring_pipeline.data.reading import Refused, Usable
from field_monitoring_pipeline.data.record import read_card
from field_monitoring_pipeline.data.store import Saved, edition_key, found_item
from field_monitoring_pipeline.presentation.write import event_card

LINK = "https://example.org/events/open-data-week/"
TODAY = dt.date(2026, 12, 2)
TITLE = "Open Data Week 2027"
ITEM = Saved("example", LINK, TITLE, LINK, TODAY)
RUNS = "Open Data Week runs from 12 to 13 March 2027 in Nairobi."
HOST = "Example Trust will host Open Data Week."
WEEK = "The week brings together people who publish and use open data across East Africa."
PAGE = f"<html><body><h1>{TITLE}</h1><p>{RUNS}</p><p>{HOST}</p><p>{WEEK}</p></body></html>".encode()
TOPICS = (Topic(name="open-data", mark="primary"),)
DATES = f'--start "2027-03-12" --start-quote "{RUNS}" --end "2027-03-13" --end-quote "{RUNS}"'
ANSWER = (
    f'fieldbook --type "conference" --attendance "in person" {DATES} --place "Nairobi" --place-quote "{RUNS}" '
    f'--organiser "Example Trust" --organiser-quote "{HOST}" --registration-not-stated --proposal-not-stated '
    f'--summary "A week for people who publish and use open data." --summary-quote "{WEEK}"'
)
DEADLINES = [
    "deadline to register: empty, because the model marked it not stated",
    "deadline to propose a session: empty, because the model marked it not stated",
]


def use(reply: str, today: dt.date = TODAY) -> Usable[Ending] | Refused:
    return prepare(today, ITEM, PAGE, TOPICS).use(reply)


def made(reply: str, today: dt.date = TODAY) -> Ending:
    answer = use(reply, today)
    assert isinstance(answer, Usable)
    return answer.record


def test_the_topic_check_reads_an_event_s_name_as_its_head_and_its_page_s_words_as_its_body() -> None:
    read = subject(ITEM, PAGE)
    assert (read.head, read.parts.head, read.parts.body) == ((TITLE,), "title", "text")
    assert WEEK in read.body
    assert "<p>" not in read.body


def test_an_event_s_text_is_its_name_then_its_page_s_words() -> None:
    prepared = prepare(TODAY, ITEM, PAGE, TOPICS)
    assert prepared.text.startswith(f"Title: {TITLE}\n")
    assert RUNS in prepared.text
    assert prepared.instructions == INSTRUCTIONS


def test_an_answer_whose_every_sentence_is_found_becomes_an_event_with_the_name_the_code_gave() -> None:
    answer = use(ANSWER)
    assert isinstance(answer, Usable)
    event = answer.record
    assert isinstance(event, Event)
    assert (event.title, event.type, event.attendance, event.link, event.identifier, event.topics) == (
        TITLE,
        "conference",
        "in person",
        LINK,
        LINK,
        TOPICS,
    )
    assert event.start == Opening(date=dt.date(2027, 3, 12), quote=RUNS, found=True)
    assert event.end == Opening(date=dt.date(2027, 3, 13), quote=RUNS, found=True)
    assert (event.registration, event.proposal, event.instructions) == (None, None, INSTRUCTIONS)
    assert (answer.notes, answer.misses) == (DEADLINES, [])


def test_an_answer_that_does_not_say_how_an_event_is_held_is_noted_and_its_card_says_not_stated() -> None:
    answer = use(ANSWER.replace('--attendance "in person" ', ""))
    assert isinstance(answer, Usable)
    event = answer.record
    assert isinstance(event, Event)
    assert event.attendance is None
    assert answer.notes == [*DEADLINES, "how it is held: empty, because the model's answer did not mention it"]
    assert "How it is held: not stated\n" in event_card(event)


@pytest.mark.parametrize("kind", get_args(EventType.__value__))
def test_each_event_type_is_read_from_an_answer(kind: EventType) -> None:
    event = made(ANSWER.replace('--type "conference"', f'--type "{kind}"'))
    assert isinstance(event, Event)
    assert event.type == kind


@pytest.mark.parametrize("held", get_args(Attendance.__value__))
def test_each_way_an_event_is_held_is_read_from_an_answer(held: Attendance) -> None:
    event = made(ANSWER.replace('--attendance "in person"', f'--attendance "{held}"'))
    assert isinstance(event, Event)
    assert event.attendance == held


def test_a_page_that_states_no_start_date_gives_no_event_yet() -> None:
    reply = ANSWER.replace(f'--start "2027-03-12" --start-quote "{RUNS}"', "--start-not-stated")
    assert made(reply) == NoDate()


@pytest.mark.parametrize(
    ("today", "reply", "ending"),
    [
        pytest.param(dt.date(2027, 3, 14), ANSWER, Ended(dt.date(2027, 3, 13)), id="its end has passed"),
        pytest.param(dt.date(2027, 3, 13), ANSWER, None, id="its last day is the run's day"),
        pytest.param(
            dt.date(2027, 3, 13),
            ANSWER.replace(f'--end "2027-03-13" --end-quote "{RUNS}"', "--end-not-stated"),
            Ended(dt.date(2027, 3, 12)),
            id="one day, its start has passed",
        ),
    ],
)
def test_an_event_whose_last_day_is_before_the_run_s_day_has_ended(
    today: dt.date, reply: str, ending: Ended | None
) -> None:
    result = made(reply, today)
    if ending is None:
        assert isinstance(result, Event)
    else:
        assert result == ending


def test_a_date_s_sentence_not_in_the_page_is_marked_and_asked_for_again() -> None:
    invented = "The week starts on 12 March 2027."
    answer = use(ANSWER.replace(f'--start-quote "{RUNS}"', f'--start-quote "{invented}"'))
    assert isinstance(answer, Usable)
    event = answer.record
    assert isinstance(event, Event)
    assert event.start == Opening(date=dt.date(2027, 3, 12), quote=invented, found=False)
    assert answer.notes == [f"start date: this sentence was not found in the page: {invented}", *DEADLINES]
    assert answer.misses == ["--start-quote: the sentence must be in the text word for word"]


@pytest.mark.parametrize(
    ("reply", "problem"),
    [
        pytest.param(
            ANSWER.replace('"conference"', '"festival"'), "type: Input should be", id="a type not of the four"
        ),
        pytest.param(ANSWER.replace('"in person"', '"hybrid"'), "attendance: Input should be", id="another way"),
        pytest.param(ANSWER.replace('"2027-03-12"', '"March 2027"'), "start.date: Input should be", id="no day"),
        pytest.param(ANSWER + ' --speaker "A name"', "--speaker is not a flag the instructions offer", id="a person"),
        pytest.param(ANSWER + ' --title "Another"', "--title is not a flag the instructions offer", id="a title"),
    ],
)
def test_an_answer_that_cannot_be_used_is_refused_with_its_problem(reply: str, problem: str) -> None:
    answer = use(reply)
    assert isinstance(answer, Refused)
    assert any(each.startswith(problem) for each in answer.problems), answer.problems


DOCUMENT = f"The trust announced its plans for the year. {RUNS} {HOST}"
FOUND = (
    f'fieldbook --title "Open Data Week 2027" --type "conference" {DATES} '
    f'--place "Nairobi" --place-quote "{RUNS}" --organiser "Example Trust" --organiser-quote "{HOST}" '
    "--registration-not-stated --proposal-not-stated --summary-not-stated"
)
CALL = "https://example.org/call"
# The call's link is not its identifier, as for a page named by its address and the code of its words.
SAVED_CALL = Saved("eiti", f"{CALL}#as-saved", "A call", CALL, TODAY)
# The first event found in a held call, named as the run names it.
FIRST = found_item(SAVED_CALL, "events", 1, TITLE, TODAY)


def test_an_event_found_in_a_held_document_is_checked_on_its_title_and_its_quoted_sentences() -> None:
    answer = prepare_held(TODAY, DOCUMENT, ()).use(f"{FOUND}\n")
    assert isinstance(answer, Usable)
    [found] = answer.record
    assert (found.order, found.subject.title, found.subject.parts.body) == (1, TITLE, "quoted sentences")
    assert found.subject.body == f"{RUNS} {RUNS} {RUNS} {HOST}"
    event = found.record(FIRST, TOPICS)
    assert isinstance(event, Event)
    assert (event.title, event.instructions, event.identifier, event.link) == (TITLE, HELD, FIRST.identifier, CALL)
    assert found.notes == [
        *DEADLINES,
        "summary: empty, because the model marked it not stated",
        "how it is held: empty, because the model's answer did not mention it",
    ]


def test_an_event_found_in_a_held_document_ends_as_an_own_event_does() -> None:
    answer = prepare_held(dt.date(2027, 4, 1), DOCUMENT, ()).use(f"{FOUND}\n")
    assert isinstance(answer, Usable)
    [found] = answer.record
    assert found.record(FIRST, TOPICS) == Ended(dt.date(2027, 3, 13))


def test_a_held_line_with_no_title_cannot_be_read_and_the_other_line_stands() -> None:
    untitled = FOUND.replace('--title "Open Data Week 2027" ', "")
    answer = prepare_held(TODAY, DOCUMENT, ()).use(f"{untitled}\n{FOUND}\n")
    assert isinstance(answer, Usable)
    assert [found.order for found in answer.record] == [2]
    assert answer.unread == ["line 1: --title must give the event's title"]


def test_the_one_line_none_means_the_document_names_no_event() -> None:
    answer = prepare_held(TODAY, DOCUMENT, ()).use("fieldbook --none")
    assert isinstance(answer, Usable)
    assert answer.record == []


@pytest.mark.parametrize(
    ("name", "offered"),
    [
        pytest.param(INSTRUCTIONS, QUOTED | ALONE, id="an event's own page"),
        pytest.param(HELD, HELD_QUOTED | ALONE | {"none"}, id="a document already held"),
    ],
)
def test_the_event_instructions_write_only_flags_the_code_offers_and_their_example_builds(
    name: str, offered: frozenset[str]
) -> None:
    text = (Path(reading.__file__).parent / "instructions" / f"{name}.md").read_text(encoding="utf-8")
    assert f"`{reading.BEGIN}`" in text
    assert f"`{reading.END}`" in text
    # Every flag the text writes, in its prose and in its example line.
    written = set(re.findall(r"--([a-z][a-z-]*)", text))
    assert ALONE <= written <= offered
    # The fields table names the facts the code reads, and its two lists are the types' own members.
    fields = set(re.findall(r"^\| ([a-z]+) \|", text, re.MULTILINE))
    assert fields == {*events.NAMES, "type", "attendance", *(["title"] if name == HELD else [])}
    [types] = re.findall(r"\| One of: (.+?) \|", text)
    [ways] = re.findall(r"one of: (.+?) \|", text)
    assert set(re.findall(r'"([^"]+)"', types)) == set(get_args(EventType.__value__))
    assert set(re.findall(r'"([^"]+)"', ways)) == set(get_args(Attendance.__value__))
    [example] = [line for line in text.splitlines() if line.startswith("fieldbook ")]
    # The example's dates lie ahead of the run's day, so it builds an event.
    if name == INSTRUCTIONS:
        answer = prepare(TODAY, ITEM, PAGE, TOPICS).use(example)
        assert isinstance(answer, Usable)
        assert isinstance(answer.record, Event)
    else:
        held = prepare_held(TODAY, "Any text.", ()).use(example)
        assert isinstance(held, Usable)
        [found] = held.record
        assert isinstance(found.record(FIRST, TOPICS), Event)


def test_an_event_s_facts_are_one_list_its_reading_its_record_and_its_card_share() -> None:
    # The dates are the facts the record holds as a date; the reading offers each named fact with the type and how it
    # is held, and the record adds what our code gives.
    dated = {name for name, field in Event.model_fields.items() if field.annotation in {Opening, Opening | None}}
    assert set(events.DATES) == dated
    assert set(events.FACTS) == {
        name for name, field in Event.model_fields.items() if field.annotation == Quoted | None
    }
    read = {flag for flag in events.QUOTED if not flag.endswith("-quote")}
    ours = {"title", "topics", "link", "identifier", "model", "instructions"}
    assert set(Event.model_fields) == read | ours
    # The card shows every fact of an event that gives them all.
    every = EVENT.model_copy(
        update={"registration": Opening(date=dt.date(2027, 2, 1), quote="Register by 1 February 2027.", found=True)}
    )
    card = event_card(every)
    assert f"Type: {every.type}\n" in card
    assert f"How it is held: {every.attendance}\n" in card
    for fact in events.NAMES:
        match getattr(every, fact):
            case Opening(date=day):
                assert f"{day.day} {day:%B %Y}\n" in card, fact
            case Quoted(value=value):
                assert f"{value}\n" in card, fact
            case other:
                raise AssertionError(f"{fact} is not given: {other}")


def _quoted(value: str, quote: str) -> Quoted:
    return Quoted(value=value, quote=quote, found=True)


EVENT = Event(
    title=TITLE,
    type="conference",
    attendance="mixed",
    start=Opening(date=dt.date(2027, 3, 12), quote=RUNS, found=True),
    end=Opening(date=dt.date(2027, 3, 13), quote=RUNS, found=True),
    place=_quoted("Nairobi and online", RUNS),
    organiser=_quoted("Example Trust", HOST),
    registration=None,
    proposal=Opening(date=dt.date(2026, 12, 15), quote="Session proposals are due by 15 December 2026.", found=False),
    summary=_quoted("A week for people who publish and use open data.", WEEK),
    topics=TOPICS,
    link=LINK,
    identifier=edition_key(LINK, dt.date(2027, 3, 12)),
    model="gemini-3.5-flash-lite",
    instructions=INSTRUCTIONS,
)
RECORDS = [
    pytest.param(EVENT, id="as read"),
    pytest.param(
        EVENT.model_copy(update=dict.fromkeys(("attendance", "end", "place", "organiser", "proposal", "summary"))),
        id="empty fields",
    ),
    pytest.param(EVENT.model_copy(update={"title": "Fête des données ’"}), id="a title not in ASCII"),
]


def test_an_event_card_gives_its_name_type_way_dates_place_organiser_deadlines_and_summary() -> None:
    assert event_card(EVENT).split("\n---\n\n", 1)[1] == (
        f"# {TITLE}\n\n"
        "Type: conference\n\n"
        "How it is held: mixed\n\n"
        f"Starts: 12 March 2027\n\n> {RUNS}\n\n"
        f"Ends: 13 March 2027\n\n> {RUNS}\n\n"
        f"Where: Nairobi and online\n\n> {RUNS}\n\n"
        f"Organiser: Example Trust\n\n> {HOST}\n\n"
        "Deadline to register: not stated\n\n"
        "Deadline to propose a session: 15 December 2026\n\n"
        "> Session proposals are due by 15 December 2026.\n\n"
        "This sentence was not found in the page.\n\n"
        f"Summary: A week for people who publish and use open data.\n\n> {WEEK}\n\n"
        f"Link: {LINK}\n\n"
        "Read by gemini-3.5-flash-lite, with the instructions events-v1\n"
    )


def test_a_found_event_card_names_the_document_it_was_found_in_under_a_sentence_not_found() -> None:
    # The card's word follows from the instructions that read the event, as its notes' word does.
    found = EVENT.model_copy(update={"instructions": HELD})
    text = event_card(found)
    assert "This sentence was not found in the document it was found in.\n" in text
    assert "not found in the page" not in text


@pytest.mark.parametrize("event", RECORDS)
def test_each_event_survives_the_round_trip_in_plain_ascii(event: Event) -> None:
    text = event_card(event)
    assert text.split("\n---\n\n", 1)[0].isascii()
    assert read_card("events", text) == event


# Every word an event card can hold, from the type: each names the text its sentences were searched in, and a card
# of each reads back.
@pytest.mark.parametrize("instructions", get_args(EventInstructions.__value__))
def test_an_event_card_of_every_instructions_word_reads_back(instructions: EventInstructions) -> None:
    event = EVENT.model_copy(update={"instructions": instructions})
    assert read_card("events", event_card(event)) == event


def test_the_event_instructions_words_are_the_two_the_reader_writes_and_each_names_its_text() -> None:
    assert set(get_args(EventInstructions.__value__)) == {INSTRUCTIONS, HELD} == set(events.SEARCHED)


def test_an_event_with_an_instructions_word_no_reader_wrote_is_refused() -> None:
    with pytest.raises(ValidationError, match="instructions"):
        Event.model_validate(EVENT.model_dump() | {"instructions": "events-v0"})
