"""Write a call record, a report record or an event record as a card.

A card is one Markdown file. On top sits the record, written by the data layer, which also reads it
back. Below is the half for people: the title, then each fact on its own line. For a call, the
publisher's own sentence sits under the summary, who can apply and where, and the source's own line under
the dates and the budget. For a report, the sentence sits under each of its six facts, after its type and
the day it was posted. For an event, the page's sentence sits under each of its dates and facts, after its
type and how it is held. A sentence or a funder's name not found has a warning under it, naming where it
was searched: the call, the report, the event's page, or, for a report or an event found in a document
already held, that document. An empty field says "not stated". The link and the model and instructions that
read the item come last.
"""

import datetime as dt

from field_monitoring_pipeline.data import events, reports
from field_monitoring_pipeline.data.models import (
    NOT_STATED,
    Call,
    Deadline,
    Event,
    Named,
    Opening,
    Quoted,
    Report,
)
from field_monitoring_pipeline.data.record import record_text

NAME_WARNING = "This name was not found in the call."
STAYS_OPEN = "stays open"


def day(date: dt.date) -> str:
    return f"{date.day} {date:%B %Y}"


def _under(fact: Opening | Deadline | Quoted, noun: str) -> list[str]:
    return [f"> {fact.quote}"] if fact.found else [f"> {fact.quote}", f"This sentence was not found in the {noun}."]


def _sentences(facts: tuple[tuple[str, Quoted | None], ...], noun: str) -> list[str]:
    paragraphs: list[str] = []
    for label, fact in facts:
        paragraphs += [f"{label}: {NOT_STATED}"] if fact is None else [f"{label}: {fact.value}", *_under(fact, noun)]
    return paragraphs


def _funder(funder: Named | None) -> list[str]:
    if funder is None:
        return [f"Funder: {NOT_STATED}"]
    return [f"Funder: {funder.name}"] if funder.found else [f"Funder: {funder.name}", NAME_WARNING]


def _call_facts(call: Call) -> list[str]:
    opening, deadline = call.opening, call.deadline
    return [
        f"# {call.title}",
        f"Type: {call.type}",
        *_funder(call.funder),
        *([f"Opens: {NOT_STATED}"] if opening is None else [f"Opens: {day(opening.date)}", *_under(opening, "call")]),
        f"Deadline: {STAYS_OPEN if deadline.date is None else day(deadline.date)}",
        *_under(deadline, "call"),
        *_sentences(
            (
                ("Budget", call.budget),
                ("Summary", call.summary),
                ("Who can apply", call.eligibility),
                ("Where", call.area),
            ),
            "call",
        ),
    ]


def _report_facts(report: Report) -> list[str]:
    published = NOT_STATED if report.published is None else day(report.published)
    return [
        f"# {report.title}",
        f"Type: {report.type}",
        f"Published: {published}",
        *_sentences(
            (
                ("Organisation", report.organisation),
                ("Who it was for", report.audience),
                ("Method", report.methodology),
                ("Results", report.results),
                ("How long it ran", report.duration),
                ("Where", report.area),
            ),
            reports.SEARCHED[report.instructions],
        ),
    ]


def _dates(dates: tuple[tuple[str, Opening | None], ...], noun: str) -> list[str]:
    paragraphs: list[str] = []
    for label, date in dates:
        paragraphs += (
            [f"{label}: {NOT_STATED}"] if date is None else [f"{label}: {day(date.date)}", *_under(date, noun)]
        )
    return paragraphs


def _event_facts(event: Event) -> list[str]:
    searched = events.SEARCHED[event.instructions]
    return [
        f"# {event.title}",
        f"Type: {event.type}",
        f"How it is held: {NOT_STATED if event.attendance is None else event.attendance}",
        *_dates((("Starts", event.start), ("Ends", event.end)), searched),
        *_sentences((("Where", event.place), ("Organiser", event.organiser)), searched),
        *_dates(
            (("Deadline to register", event.registration), ("Deadline to propose a session", event.proposal)),
            searched,
        ),
        *_sentences((("Summary", event.summary),), searched),
    ]


def _card(record: Call | Report | Event, facts: list[str]) -> str:
    # Each paragraph stands apart, because github.com joins lines that touch and takes a line after a quote into it.
    paragraphs = [
        *facts,
        f"Link: {record.link}",
        f"Read by {record.model}, with the instructions {record.instructions}",
    ]
    return record_text(record) + "\n" + "\n\n".join(paragraphs) + "\n"


def card(call: Call) -> str:
    return _card(call, _call_facts(call))


def report_card(report: Report) -> str:
    return _card(report, _report_facts(report))


def event_card(event: Event) -> str:
    return _card(event, _event_facts(event))
