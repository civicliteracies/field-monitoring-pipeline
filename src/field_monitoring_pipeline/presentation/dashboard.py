"""Build the dashboard page from the call cards, the report cards and the log.

The page is one HTML file: the template beside this module, with one JSON block whose shape is `Block`. Python
decides the words, labels, names, meanings, addresses, numbers, orders and groups the page shows and writes them
into the block: the choices each filter offers, in order, how much a closed card shows, and how a report's age is
worded among them. The script keeps four forms of its own: a card's topics past its limit, written "+" and their
number; a tile's line, "last run" and the run's time joined by a comma; the budget filter's two choices, stated and
not stated; and the "not stated" choice of the funder, budget, organisation, year and format filters, offered when
an item does not state the value. The page's script draws what it is given, and its own names (a call's states, the
views, the groups, the mark styles) are the ones the types here declare. What depends on the reader's own day is the
script's to decide, from the block's days and limits: a call's state, the days to its deadline, the deadline
filter's counts, whether a report is new and how long ago it was published. What it counts depends on that day and
on the reader's filters, so the script words each count itself, with the words the block gives: a count of things
the one way the run's own counts are worded, and the count beside a filter's choice in the block's own form for it.
The page's own words are in `page_words.py`, what they mean in `page_help.py`, and the log's groups in `groups.py`.
Each fact comes from the code that writes the cards, with its label, its sentence and its warning, so the page and
the card say the same words; the block holds each fact once, and a call's heading, a card's brief facts, the facts
its filters choose by and the facts its search searches are their places among its facts. A log row holds its status
as it was written and as it is shown, and its run's time is held once, by the run. A card shows its heading (a
call's summary; a report's title), its dated row, two of its facts, and its topics; opened, every fact. A report
shows the format of the copy its text was read from: its own, or that of the call it was found in, the source's
record of the call when one is kept. A link is clickable only when it is an http or https address; any other, or one
that cannot be read as an address, is shown as text. A call's open, forthcoming and closed days are written here,
each state from its day on, and a call that opens after its deadline is never open. In the block every `<` is
written as its JSON escape, so no card or log text can end the script element. No date of the build goes in, so the
same cards, log and topic list give the same page.
"""

import dataclasses
import datetime as dt
import json
from collections.abc import Mapping
from pathlib import Path
from typing import NewType, TypedDict
from urllib.parse import urlsplit

from field_monitoring_pipeline.data.layout import counted, layout
from field_monitoring_pipeline.data.models import Call, Report
from field_monitoring_pipeline.data.reports import SEARCHED
from field_monitoring_pipeline.data.settings import TopicList
from field_monitoring_pipeline.data.store import LOG, Copy, LogRow
from field_monitoring_pipeline.presentation.groups import GROUP_ENTRIES, KINDS, WRITTEN, Group, GroupEntry, group
from field_monitoring_pipeline.presentation.page_help import Help, help_panel, meanings, topic_meanings
from field_monitoring_pipeline.presentation.page_words import (
    AGES,
    CALL_FIELDS,
    CALL_SEARCHED,
    FRESH,
    LIMITS,
    LOG_SEARCHED,
    REPORT_FIELDS,
    REPORT_SEARCHED,
    SITE,
    SOON,
    STATES,
    TYPE_NAMES,
    VIEWS,
    WINDOWS,
    WORDS,
    Limits,
    State,
    StateEntry,
    Style,
    View,
    Words,
    format_name,
    topic_shown,
)
from field_monitoring_pipeline.presentation.publish import address
from field_monitoring_pipeline.presentation.write import (
    CALL,
    PUBLISHED,
    Fact,
    call_facts,
    label,
    published,
    report_facts,
)

TEMPLATE = Path(__file__).parent / "dashboard.html"
# The place in the template where the data goes.
DATA = "/*FIELDBOOK DATA*/"
# The links a reader can open: those of the web. Any other link is shown as text.
WEB = ("http", "https")
# Where a fact stands among a card's facts.
Place = NewType("Place", int)


class Entry(TypedDict):
    # What a call and a report both show: closed, its heading, its type, its dated row, its brief facts, by their
    # places among its facts, and its topics; opened, every fact. The facts its search searches are named by their
    # places too. A report's heading is its title.
    title: str
    type: str
    identifier: str
    brief: list[Place]
    facts: list[Fact]
    searched: list[Place]
    topics: list[str]
    href: str | None
    open: str
    card: str


class CallEntry(Entry):
    # Its heading is its summary, by its place among its facts, so its title is shown once the card is opened.
    head: Place
    # Its dated row is its deadline, by its place among its facts.
    date: Place
    # From each day on, the call's state; the first holds from the start.
    states: list[tuple[str | None, State]]
    deadline: str | None
    # The facts the call filters choose by, by their places among its facts.
    funder: Place
    budget: Place


class ReportEntry(Entry):
    # Its dated row is the day it was published, which is not among its facts.
    date: Fact
    published: str | None
    # The fact the report filters choose by, by its place among its facts, and the values they choose by; a format is
    # not stated when it cannot be told from the copy the report's text was read from.
    organisation: Place
    year: str | None
    format: str | None


class Choices(TypedDict):
    # The values each filter offers, in the order it offers them; a filter of a value an item may not state also
    # offers "not stated" when an item does not state it.
    call_types: list[str]
    call_topics: list[str]
    funders: list[str]
    report_types: list[str]
    report_topics: list[str]
    organisations: list[str]
    years: list[str]
    formats: list[str]


class RowEntry(TypedDict):
    # A row's status as it was written, and as it is shown: with a capital letter, as a fact's label is.
    status: str
    shown: str
    group: Group
    text: str
    href: str | None
    reason: str
    identifier: str


class Run(TypedDict):
    # The time is the run's, held once for all its rows.
    time: str
    rows: list[RowEntry]


class LastRun(TypedDict):
    time: str
    # What the run wrote and its rows in error, each a count in words.
    parts: list[str]
    # How many of its rows each group holds.
    counts: dict[Group, int]


class Block(TypedDict):
    words: Words
    views: list[View]
    states: list[StateEntry]
    groups: list[GroupEntry]
    # A deadline this many days away or fewer is marked in this style; the first that holds is used.
    soon: list[tuple[int, Style]]
    # A report published this many days ago or fewer is new, marked in this style.
    fresh: tuple[int, Style]
    # The deadline filter's choices.
    windows: list[tuple[int, str]]
    # How long ago a report was published, by the first that holds: under this many days (none for any number), in
    # units of this many days, with the word for one and for any other number.
    ages: list[tuple[int | None, float, str, str]]
    limits: Limits
    choices: Choices
    # The fields each search searches: a call's and a report's own, beside the facts each names by their places,
    # and the log rows'.
    call_searched: list[str]
    report_searched: list[str]
    log_searched: list[str]
    # Each word a reader can point at, in small letters, with its meaning, and each listed topic by its shown words.
    meanings: dict[str, str]
    topic_meanings: dict[str, str]
    help: Help
    calls: list[CallEntry]
    reports: list[ReportEntry]
    runs: list[Run]
    last_run: LastRun | None
    log: str
    site: str


ONE_DAY = dt.timedelta(days=1)


def href(link: str) -> str | None:
    # The record keeps the link as given; the page makes it clickable only when it is a web address.
    try:
        scheme = urlsplit(link).scheme
    except ValueError:
        return None
    return link if scheme in WEB else None


def closed_from(deadline: dt.date) -> dt.date:
    # The one place the page says when a call closes: a deadline's own day is still open, as `fetch.on_or_after`
    # keeps a given day, so a call is closed from the next.
    return deadline + ONE_DAY


def _states(call: Call) -> list[tuple[str | None, State]]:
    # A call that opens on or after the day it closes never reads open.
    opening = None if call.opening is None else call.opening.date
    closed = None if call.deadline.date is None else closed_from(call.deadline.date)
    states: list[tuple[str | None, State]] = [(None, "open" if opening is None else "forthcoming")]
    if opening is not None and (closed is None or opening < closed):
        states.append((opening.isoformat(), "open"))
    if closed is not None:
        states.append((closed.isoformat(), "closed"))
    return states


def _at(facts: dict[str, Fact], *names: str) -> list[Place]:
    # Where facts stand among a card's facts, by their names.
    return [Place(list(facts).index(name)) for name in names]


def _call(path: str, call: Call, listed: TopicList) -> CallEntry:
    facts = call_facts(call)
    deadline = call.deadline.date
    [head, date, funder, budget] = _at(facts, "summary", "deadline", "funder", "budget")
    return {
        "title": call.title,
        "head": head,
        "type": TYPE_NAMES[call.type],
        "identifier": call.identifier,
        "date": date,
        "brief": [funder, budget],
        "states": _states(call),
        "deadline": None if deadline is None else deadline.isoformat(),
        "funder": funder,
        "budget": budget,
        "facts": list(facts.values()),
        "searched": _at(facts, *CALL_SEARCHED),
        "topics": [topic_shown(topic.name, listed) for topic in call.topics],
        "href": href(call.link),
        "open": f"Open the {CALL}",
        "card": address(path),
    }


def _report(path: str, report: Report, kept: Copy | None, listed: TopicList) -> ReportEntry:
    facts = report_facts(report)
    [organisation] = _at(facts, "organisation")
    return {
        "title": report.title,
        "type": TYPE_NAMES[report.type],
        "identifier": report.identifier,
        "date": Fact(PUBLISHED, published(report)),
        "brief": [organisation, *_at(facts, "audience")],
        "published": None if report.published is None else report.published.isoformat(),
        "organisation": organisation,
        "year": None if report.published is None else str(report.published.year),
        "format": None if kept is None else format_name(kept),
        "facts": list(facts.values()),
        "searched": _at(facts, *REPORT_SEARCHED),
        "topics": [topic_shown(topic.name, listed) for topic in report.topics],
        "href": href(report.link),
        # The link opens the text the report's sentences were searched in: the report, or the document it was found in.
        "open": f"Open the {SEARCHED[report.instructions]}",
        "card": address(path),
    }


def _by_deadline(entry: CallEntry) -> tuple[bool, str, str]:
    # Dated deadlines first, the soonest first, then the calls that stay open, by title.
    deadline = entry["deadline"]
    return (deadline is None, "" if deadline is None else deadline, entry["title"])


def _by_published(entry: tuple[str, Report]) -> tuple[bool, int, str]:
    # Newest reports first; a report with no day stated comes last, by title.
    _, report = entry
    return (report.published is None, 0 if report.published is None else -report.published.toordinal(), report.title)


def when(fetched: str) -> str:
    time = dt.datetime.fromisoformat(fetched).astimezone(dt.UTC)
    return f"{time.day} {time:%B %Y, %H:%M} UTC"


def _row(row: LogRow) -> RowEntry:
    link = row["link"]
    text = row["title"] or row["identifier"] or link or row["source"]
    return {
        "status": row["status"],
        "shown": label(row["status"]),
        "group": group(row["status"]),
        "text": text,
        "href": href(link),
        "reason": row["reason"],
        "identifier": row["identifier"],
    }


def _runs(rows: list[LogRow]) -> list[Run]:
    # A run is the rows of one fetched time, newest first; its rows keep the log's order.
    runs: dict[str, list[RowEntry]] = {}
    for row in rows:
        runs.setdefault(row["fetched"], []).append(_row(row))
    return [{"time": when(fetched), "rows": runs[fetched]} for fetched in sorted(runs, reverse=True)]


def _last_run(runs: list[Run]) -> LastRun | None:
    # The newest run's time, with its count of each thing it wrote, a card or a record, and of rows in error, in the
    # errors group's own words, and how many of its rows each group holds. A thing the run wrote none of is left out;
    # a run that wrote nothing shows the first, as "0 cards written".
    if not runs:
        return None
    rows = runs[0]["rows"]
    printed = {layout(kind).written: layout(kind).printed for kind in KINDS}
    counts = [(word, sum(row["status"] == word for row in rows)) for word in WRITTEN]
    shown = [(word, number) for word, number in counts if number] or counts[:1]
    written = [counted(number, word, printed[word]) for word, number in shown]
    held: dict[Group, int] = {
        entry["key"]: sum(row["group"] == entry["key"] for row in rows) for entry in GROUP_ENTRIES
    }
    [errors] = [
        counted(held[entry["key"]], entry["one"], entry["many"]) for entry in GROUP_ENTRIES if entry["key"] == "errors"
    ]
    return {"time": runs[0]["time"], "parts": [*written, errors], "counts": held}


def _sorted(values: list[str | None]) -> list[str]:
    # Each value stated, once, in the order of its letters.
    return sorted({value for value in values if value is not None})


def _value(entry: Entry, at: Place) -> str | None:
    return entry["facts"][at].value


def _choices(calls: list[CallEntry], reports: list[ReportEntry]) -> Choices:
    # The newest year first, as the reports come.
    return {
        "call_types": _sorted([call["type"] for call in calls]),
        "call_topics": _sorted([topic for call in calls for topic in call["topics"]]),
        "funders": _sorted([_value(call, call["funder"]) for call in calls]),
        "report_types": _sorted([report["type"] for report in reports]),
        "report_topics": _sorted([topic for report in reports for topic in report["topics"]]),
        "organisations": _sorted([_value(report, report["organisation"]) for report in reports]),
        "years": _sorted([report["year"] for report in reports])[::-1],
        "formats": _sorted([report["format"] for report in reports]),
    }


def page(
    calls: list[tuple[str, Call]],
    reports: list[tuple[str, Report]],
    rows: list[LogRow],
    kept: Mapping[str, Copy | None],
    listed: TopicList,
) -> str:
    # `kept` names, by each report's identifier, how the copy its text was read from is kept, or none when that
    # cannot be told; a report it does not name stops the build.
    runs = _runs(rows)
    shown_calls = sorted((_call(path, call, listed) for path, call in calls), key=_by_deadline)
    shown_reports = [
        _report(path, report, kept[report.identifier], listed) for path, report in sorted(reports, key=_by_published)
    ]
    data: Block = {
        "words": WORDS,
        "views": VIEWS,
        "states": STATES,
        "groups": GROUP_ENTRIES,
        "soon": SOON,
        "fresh": FRESH,
        "windows": WINDOWS,
        "ages": AGES,
        "limits": LIMITS,
        "choices": _choices(shown_calls, shown_reports),
        "call_searched": list(CALL_FIELDS),
        "report_searched": list(REPORT_FIELDS),
        "log_searched": list(LOG_SEARCHED),
        "meanings": meanings(),
        "topic_meanings": topic_meanings(listed),
        "help": help_panel(listed),
        "calls": shown_calls,
        "reports": shown_reports,
        "runs": runs,
        "last_run": _last_run(runs),
        "log": address(LOG.as_posix()),
        "site": SITE,
    }
    # A fact is written as its fields, by name.
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=dataclasses.asdict)
    return TEMPLATE.read_text(encoding="utf-8").replace(DATA, text.replace("<", "\\u003c"), 1)
