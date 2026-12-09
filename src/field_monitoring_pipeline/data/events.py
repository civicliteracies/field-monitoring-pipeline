"""Read one stored event page into an event record, or into the end that gives it no card.

An event's stored copy is its web page. The topic check reads the event's name as its head and the page's
visible words as its body. The text the model reads is a labelled title line, then those words. The model
names the event's type, how it is held, and the facts it states: the start and end dates, the place, the
organiser, the deadline to register, the deadline to propose a session and a summary, each with its
sentence. A page that states no start date gives no event yet: its end is no date stated. An event whose last
day, its end or else its start, is before the run's day has ended. Any other gives its record, with the topics
the check made, the link, the identifier and the names of the model and the instructions. Each sentence is
marked found or not found, and a note names each one not found and each fact left empty, and why.

A document of another kind already held is read once more for the events it names, with instructions of its
own: one command line per event, or the one line that says none. Each line gives an event its title, its type
and its facts, each sentence searched for in that document; an event found so is checked on its line's title
and the sentences its line quotes, and ends as an own event does. Its notes speak of the document it was found
in.
"""

import datetime as dt
from dataclasses import dataclass
from functools import partial

from pydantic import BaseModel, ConfigDict

from field_monitoring_pipeline.data.fetch import on_or_after
from field_monitoring_pipeline.data.models import (
    Attendance,
    Event,
    EventInstructions,
    EventType,
    Opening,
    Quoted,
    Topic,
)
from field_monitoring_pipeline.data.reading import (
    AGAIN,
    FOUND_IN,
    MODEL,
    NOT_MENTIONED,
    Answer,
    Found,
    Prepared,
    Usable,
    answered,
    dated,
    fact_notes,
    flags,
    found_line,
    found_title,
    line,
    pair,
    prepare_found,
    sentence_misses,
)
from field_monitoring_pipeline.data.reports import Stored, stored_copy
from field_monitoring_pipeline.data.store import Downloaded, Saved
from field_monitoring_pipeline.data.tags import Parts, Subject

INSTRUCTIONS: EventInstructions = "events-v1"
HELD: EventInstructions = "events-held-v1"
# The text an event's sentences were searched in, named by the instructions that read it, for its notes and its card.
SEARCHED: dict[EventInstructions, str] = {"events-v1": "page", "events-held-v1": FOUND_IN}
PARTS = Parts(head="title", body="text")
# How a note names each fact, in the record's own order.
NAMES = {
    "start": "start date",
    "end": "end date",
    "place": "place",
    "organiser": "organiser",
    "registration": "deadline to register",
    "proposal": "deadline to propose a session",
    "summary": "summary",
}
# The dates, each a date with its sentence; every other fact is a value with its sentence.
DATES = ("start", "end", "registration", "proposal")
FACTS = tuple(name for name in NAMES if name not in DATES)
QUOTED = frozenset({
    "type",
    "attendance",
    *FACTS,
    *DATES,
    *(f"{name}-quote" for name in (*FACTS, *DATES)),
})
# How it is held is a choice from a list, given or left out: only the facts with a sentence may be marked not stated.
ALONE = frozenset(f"{name}-not-stated" for name in (*FACTS, *DATES))
ATTENDANCE = "how it is held"


@dataclass(frozen=True)
class Ended:
    """An event whose last day is before the run's day: it gets no card."""

    last: dt.date


@dataclass(frozen=True)
class NoDate:
    """A page that states no start date: no event yet, so no card."""


type Ending = Event | Ended | NoDate


class _Read(BaseModel):
    # What one command line gives of an event, its start not yet required.
    model_config = ConfigDict(extra="forbid", frozen=True)

    type: EventType
    attendance: Attendance | None
    start: Opening | None
    end: Opening | None
    place: Quoted | None
    organiser: Quoted | None
    registration: Opening | None
    proposal: Opening | None
    summary: Quoted | None


def _given(given: dict[str, object], words: str) -> _Read:
    return _Read.model_validate({
        "type": given.get("type"),
        "attendance": given.get("attendance"),
        **{fact: pair(given, fact, words) for fact in FACTS},
        **{name: dated(given, name, words) for name in DATES},
    })


def _facts(read: _Read) -> dict[str, Quoted | Opening | None]:
    return {name: getattr(read, name) for name in NAMES}


def _notes(read: _Read, given: dict[str, object], how: EventInstructions) -> list[str]:
    # A note for each sentence not found and each fact left empty, and for how it is held when the answer leaves
    # it out, with the reason every empty fact gets.
    held = [] if read.attendance is not None else [f"{ATTENDANCE}: {NOT_MENTIONED}"]
    return [*fact_notes(NAMES, _facts(read), given, SEARCHED[how]), *held]


def _end(
    read: _Read,
    title: str,
    topics: tuple[Topic, ...],
    link: str,
    identifier: str,
    how: EventInstructions,
    today: dt.date,
) -> Ending:
    # An event is a gathering with a set date that has not passed: its last day is its end, else its start.
    if read.start is None:
        return NoDate()
    last = read.end.date if read.end is not None else read.start.date
    if not on_or_after(last, today):
        return Ended(last)
    return Event.model_validate({
        "title": title,
        **read.model_dump(),
        "topics": topics,
        "link": link,
        "identifier": identifier,
        "model": MODEL,
        "instructions": how,
    })


def _use(stored: Stored, topics: tuple[Topic, ...], today: dt.date, reply: str) -> Answer[Ending]:
    def use() -> Usable[Ending]:
        given = flags(line(reply), alone=ALONE, quoted=QUOTED)
        read = _given(given, stored.words)
        made = _end(read, stored.title, topics, stored.link, stored.identifier, INSTRUCTIONS, today)
        return Usable(record=made, notes=_notes(read, given, INSTRUCTIONS), misses=sentence_misses(_facts(read)))

    return answered(use)


def _stored(item: Saved, kept: bytes) -> Stored:
    return stored_copy(item, Downloaded("html", kept, None))


def subject(item: Saved, kept: bytes) -> Subject:
    # The head is the event's name; the body is the page's visible words.
    return Subject(title=item.title, other_titles=(), body=_stored(item, kept).body, parts=PARTS)


def prepare(today: dt.date, item: Saved, kept: bytes, topics: tuple[Topic, ...]) -> Prepared[Ending]:
    stored = _stored(item, kept)
    return Prepared(
        text=stored.text, instructions=INSTRUCTIONS, again=AGAIN, use=lambda reply: _use(stored, topics, today, reply)
    )


# A found event's title is the model's, so only a held document's line gives one.
HELD_QUOTED = QUOTED | {"title"}


def _found(today: dt.date, document: str, order: int, command: str) -> tuple[Found[Ending], list[str]]:
    given = flags(command, alone=ALONE, quoted=HELD_QUOTED)
    title = found_title(given, "event")
    read = _given(given, document)
    facts = _facts(read)

    def record(item: Saved, topics: tuple[Topic, ...]) -> Ending:
        return _end(read, title, topics, item.link, item.identifier, HELD, today)

    return found_line(order, title, facts, record, _notes(read, given, HELD))


def prepare_held(today: dt.date, text: str, earlier: tuple[str, ...]) -> Prepared[list[Found[Ending]]]:
    # The events a document of another kind names, one per command line of the answer.
    return prepare_found(text, earlier, HELD, partial(_found, today))
