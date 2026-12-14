"""Write a call record, a report record or an event record as a card.

A card is one Markdown file. On top sits the record, written by the data layer, which also reads it
back. Below is the half for people: the title, then each fact on its own line. For a call, the
publisher's own sentence sits under the summary, who can apply and where, and the source's own line under
the dates and the budget. For a report, the sentence sits under each of its six facts, after its type and
the day it was posted. For an event, the page's sentence sits under each of its dates and facts, after its
type and how it is held. A sentence or a funder's name not found has a warning under it, naming where it
was searched: the call, the report, the event's page, or, for a report or an event found in a document
already held, that document. An empty field says "not stated". The link and the model and instructions that
read the item come last. Each fact of a call and of a report, with its label, its sentence and its warning, what
an empty field says, and the day a report was published, are made here once, and the feed and the dashboard take
them from here.
"""

import datetime as dt
from dataclasses import dataclass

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

# Where a call's sentences and its funder's name were searched.
CALL = "call"
NAME_WARNING = f"This name was not found in the {CALL}."
STAYS_OPEN = "stays open"
PUBLISHED = "Published"


@dataclass(frozen=True)
class Fact:
    """A fact as the card and the page show it.

    Its label, its value (none when the source does not give it), the source's own sentence, and the warning
    when that sentence or name was not found.
    """

    label: str
    value: str | None
    quote: str | None = None
    warning: str | None = None


def day(date: dt.date) -> str:
    return f"{date.day} {date:%B %Y}"


def not_found(noun: str) -> str:
    # The warning under a sentence not found, naming where it was searched.
    return f"This sentence was not found in the {noun}."


def label(name: str) -> str:
    # A fact's label: the name its notes give it, with a capital letter.
    return name[:1].upper() + name[1:]


def _warning(fact: Opening | Deadline | Quoted, noun: str) -> str | None:
    return None if fact.found else not_found(noun)


def _quoted(name: str, fact: Quoted | None, noun: str) -> Fact:
    return Fact(name, None) if fact is None else Fact(name, fact.value, fact.quote, _warning(fact, noun))


def _dated(name: str, date: Opening | None, noun: str) -> Fact:
    return Fact(name, None) if date is None else Fact(name, day(date.date), date.quote, _warning(date, noun))


# A call's facts by their names in the record, each with its label, in the order the card gives them.
CALL_LABELS = {
    "funder": "Funder",
    "opening": "Opens",
    "deadline": "Deadline",
    "budget": "Budget",
    "summary": "Summary",
    "eligibility": "Who can apply",
    "area": "Where",
}


def _funder(funder: Named | None) -> Fact:
    if funder is None:
        return Fact(CALL_LABELS["funder"], None)
    return Fact(CALL_LABELS["funder"], funder.name, warning=None if funder.found else NAME_WARNING)


def call_facts(call: Call) -> dict[str, Fact]:
    deadline = call.deadline
    shown = STAYS_OPEN if deadline.date is None else day(deadline.date)
    labels = CALL_LABELS
    return {
        "funder": _funder(call.funder),
        "opening": _dated(labels["opening"], call.opening, CALL),
        "deadline": Fact(labels["deadline"], shown, deadline.quote, _warning(deadline, CALL)),
        "budget": _quoted(labels["budget"], call.budget, CALL),
        "summary": _quoted(labels["summary"], call.summary, CALL),
        "eligibility": _quoted(labels["eligibility"], call.eligibility, CALL),
        "area": _quoted(labels["area"], call.area, CALL),
    }


def report_facts(report: Report) -> dict[str, Fact]:
    # The report's six facts by their names, in the order its notes give them, each searched in the text its own
    # instructions word names.
    noun = reports.SEARCHED[report.instructions]
    values = reports.fact_values(report)
    return {name: _quoted(label(reports.NAMES[name]), fact, noun) for name, fact in values.items()}


def stated(value: str | None) -> str:
    # A fact's value as a card and the feed write it: an empty field says "not stated".
    return NOT_STATED if value is None else value


def _lines(fact: Fact) -> list[str]:
    head = f"{fact.label}: {stated(fact.value)}"
    quote = [] if fact.quote is None else [f"> {fact.quote}"]
    return [head, *quote, *([] if fact.warning is None else [fact.warning])]


def _paragraphs(facts: tuple[Fact, ...]) -> list[str]:
    return [line for fact in facts for line in _lines(fact)]


def _event_facts(event: Event) -> list[str]:
    searched = events.SEARCHED[event.instructions]
    return [
        f"# {event.title}",
        *_paragraphs((
            Fact("Type", event.type),
            Fact("How it is held", event.attendance),
            _dated("Starts", event.start, searched),
            _dated("Ends", event.end, searched),
            _quoted("Where", event.place, searched),
            _quoted("Organiser", event.organiser, searched),
            _dated("Deadline to register", event.registration, searched),
            _dated("Deadline to propose a session", event.proposal, searched),
            _quoted("Summary", event.summary, searched),
        )),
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
    return _card(call, [f"# {call.title}", *_paragraphs((Fact("Type", call.type), *call_facts(call).values()))])


def published(report: Report) -> str | None:
    # The day a report was published, as its card and the page show it.
    return None if report.published is None else day(report.published)


def report_card(report: Report) -> str:
    head = (Fact("Type", report.type), Fact(PUBLISHED, published(report)))
    return _card(report, [f"# {report.title}", *_paragraphs((*head, *report_facts(report).values()))])


def event_card(event: Event) -> str:
    return _card(event, _event_facts(event))
