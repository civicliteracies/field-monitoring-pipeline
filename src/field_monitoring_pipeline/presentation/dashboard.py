"""Build the dashboard page from the call cards, the report cards and the log.

The page is one HTML file: the template beside this module, with one JSON block whose shape is `Block`. Python
decides every word, label, address, order and group the page shows and writes it into the block; the page's script
only draws what it is given, and its own names (a call's states, the views, the mark styles) are the ones the
types here declare. The page's own words are in `page_words.py`. Each fact comes from the code that writes the
cards, with its label, its sentence and its warning, so the page and the card say the same words. Each log row
carries its group, given by `group` from the status words `store.py` and `layout.py` define: errors, results, set
aside, or other, which shows only under everything. A held document's status has the group of its word, and a held
document read is a result. A status in no group stops the build with the status named. A link is clickable only
when it is an http or https address; any other, or one that cannot be read as an address, is shown as text. A
call's open, forthcoming and closed days are written here, each state from its day on, and a call that opens after
its deadline is never open; the script picks the state that holds on the reader's own day. In the block every `<`
is written as its JSON escape, so no card or log text can end the script element. No date of the build goes in, so
the same cards and log give the same page.
"""

import dataclasses
import datetime as dt
import json
from pathlib import Path
from typing import Literal, TypedDict, cast, get_args, get_type_hints
from urllib.parse import urlsplit

from field_monitoring_pipeline.data.layout import SavedWord, Written, counted, layout
from field_monitoring_pipeline.data.models import Call, Kind, Report
from field_monitoring_pipeline.data.reports import SEARCHED
from field_monitoring_pipeline.data.store import (
    LOG,
    AnswerWord,
    HeldWord,
    LeftOut,
    LogRow,
    NoText,
    RequestWord,
    TurnedAway,
    held_status,
)
from field_monitoring_pipeline.presentation.page_words import (
    CALL_SEARCHED,
    REPORT_SEARCHED,
    SITE,
    STATES,
    VIEWS,
    WORDS,
    State,
    StateEntry,
    View,
    Words,
)
from field_monitoring_pipeline.presentation.publish import address
from field_monitoring_pipeline.presentation.write import CALL, Fact, call_facts, published, report_facts

type Group = Literal["errors", "results", "set aside", "other"]
# The mark styles the template's style sheet defines.
type Style = Literal["nv", "ok", "wa", "er"]

TEMPLATE = Path(__file__).parent / "dashboard.html"
# The place in the template where the data goes.
DATA = "/*FIELDBOOK DATA*/"
KINDS: tuple[Kind, ...] = get_args(Kind.__value__)
SAVED: tuple[SavedWord, ...] = get_args(SavedWord.__value__)
WRITTEN: tuple[Written, ...] = get_args(Written.__value__)
ANSWERS: tuple[AnswerWord, ...] = get_args(AnswerWord.__value__)
TURNED_AWAY: tuple[TurnedAway, ...] = get_args(TurnedAway.__value__)
NO_TEXT: tuple[NoText, ...] = get_args(NoText.__value__)
LEFT_OUT: tuple[LeftOut, ...] = get_args(LeftOut.__value__)
# The links a reader can open: those of the web. Any other link is shown as text.
WEB = ("http", "https")


def _words(alias: object) -> tuple[str, ...]:
    # The words of a type made of literal types, through the aliases it is made of.
    value: object = getattr(alias, "__value__", alias)
    parts: tuple[object, ...] = get_args(value)
    return tuple(word for part in parts for word in ((part,) if isinstance(part, str) else _words(part)))


# Every word a held document's status can carry: the words `held_status` takes.
HELD = cast("tuple[RequestWord | HeldWord, ...]", _words(get_type_hints(held_status)["word"]))
# The held words that are a result though no row holds them alone.
HELD_RESULTS: tuple[HeldWord, ...] = ("read",)
# Each group's words, a held word among them; a held document's status has the group of its word.
_PLAIN: dict[Group, frozenset[str]] = {
    "errors": frozenset({"failed", *TURNED_AWAY, *NO_TEXT, *LEFT_OUT}),
    "results": frozenset({*SAVED, *WRITTEN, "edition carded", "successful", *HELD_RESULTS}),
    "set aside": frozenset({"set aside"}),
    "other": frozenset({"nothing new", *ANSWERS, "ended", "no date stated", "edition already carded"}),
}
GROUPS: dict[Group, frozenset[str]] = {
    name: (words - set(HELD_RESULTS)) | {held_status(word, kind) for word in HELD if word in words for kind in KINDS}
    for name, words in _PLAIN.items()
}


class GroupEntry(TypedDict):
    # A group: its name, the style of its marks, and whether it has its own filter and tile.
    key: Group
    name: str
    style: Style
    tile: bool


class Entry(TypedDict):
    # What a call and a report both show.
    title: str
    type: str
    identifier: str
    facts: list[Fact]
    topics: list[str]
    href: str | None
    open: str
    card: str
    search: str


class CallEntry(Entry):
    # From each day on, the call's state; the first holds from the start.
    states: list[tuple[str | None, State]]
    deadline: str | None
    due: str | None
    opens: str | None


class ReportEntry(Entry):
    published: str | None


class RowEntry(TypedDict):
    status: str
    group: Group
    text: str
    href: str | None
    reason: str
    identifier: str
    time: str


class Run(TypedDict):
    time: str
    rows: list[RowEntry]


class LastRun(TypedDict):
    time: str
    parts: list[str]


class Block(TypedDict):
    words: Words
    views: list[View]
    states: list[StateEntry]
    groups: list[GroupEntry]
    # A deadline this many days away or fewer is marked in this style; the first that holds is used.
    soon: list[tuple[int, Style]]
    calls: list[CallEntry]
    # The calls' places in `calls`, by opening date, the earliest first; calls with no opening are not in it.
    by_opening: list[int]
    reports: list[ReportEntry]
    runs: list[Run]
    last_run: LastRun | None
    log: str
    site: str


GROUP_ENTRIES: list[GroupEntry] = [
    {"key": "errors", "name": "Errors", "style": "er", "tile": True},
    {"key": "results", "name": "Results", "style": "ok", "tile": True},
    {"key": "set aside", "name": "Set aside", "style": "wa", "tile": True},
    {"key": "other", "name": "Other", "style": "nv", "tile": False},
]
SOON: list[tuple[int, Style]] = [(7, "er"), (30, "wa")]
ONE_DAY = dt.timedelta(days=1)


def group(status: str) -> Group:
    for name, words in GROUPS.items():
        if status in words:
            return name
    message = f"The log's status {status!r} has no group on the dashboard."
    raise ValueError(message)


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


def _search(*texts: str | None) -> str:
    return " ".join(text for text in texts if text).lower()


def _call(path: str, call: Call) -> CallEntry:
    facts = call_facts(call)
    deadline = call.deadline.date
    return {
        "title": call.title,
        "type": call.type,
        "identifier": call.identifier,
        "states": _states(call),
        "deadline": None if deadline is None else deadline.isoformat(),
        "due": facts["deadline"].value,
        "opens": facts["opening"].value,
        "facts": list(facts.values()),
        "topics": [topic.name for topic in call.topics],
        "href": href(call.link),
        "open": f"Open the {CALL}",
        "card": address(path),
        "search": _search(call.title, call.identifier, *(facts[name].value for name in CALL_SEARCHED)),
    }


def _report(path: str, report: Report) -> ReportEntry:
    facts = report_facts(report)
    return {
        "title": report.title,
        "type": report.type,
        "identifier": report.identifier,
        "published": published(report),
        "facts": list(facts.values()),
        "topics": [topic.name for topic in report.topics],
        "href": href(report.link),
        # The link opens the text the report's sentences were searched in: the report, or the document it was found in.
        "open": f"Open the {SEARCHED[report.instructions]}",
        "card": address(path),
        "search": _search(report.title, *(facts[name].value for name in REPORT_SEARCHED)),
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
    return f"{time.day} {time:%b %Y, %H:%M} UTC"


def _row(row: LogRow) -> RowEntry:
    link = row["link"]
    text = row["title"] or row["identifier"] or link or row["source"]
    return {
        "status": row["status"],
        "group": group(row["status"]),
        "text": text,
        "href": href(link),
        "reason": row["reason"],
        "identifier": row["identifier"],
        "time": when(row["fetched"]),
    }


def _runs(rows: list[LogRow]) -> list[Run]:
    # A run is the rows of one fetched time, newest first; its rows keep the log's order.
    runs: dict[str, list[RowEntry]] = {}
    for row in rows:
        runs.setdefault(row["fetched"], []).append(_row(row))
    return [{"time": when(fetched), "rows": runs[fetched]} for fetched in sorted(runs, reverse=True)]


def _last_run(runs: list[Run]) -> LastRun | None:
    # The newest run's time, with its count of each thing it wrote, a card or a record, and of rows in error. A thing
    # the run wrote none of is left out; a run that wrote nothing shows the first, as "0 cards written".
    if not runs:
        return None
    rows = runs[0]["rows"]
    printed = {layout(kind).written: layout(kind).printed for kind in KINDS}
    counts = [(word, sum(row["status"] == word for row in rows)) for word in WRITTEN]
    shown = [(word, number) for word, number in counts if number] or counts[:1]
    written = [counted(number, word, printed[word]) for word, number in shown]
    errors = counted(sum(row["group"] == "errors" for row in rows), "error", "errors")
    return {"time": runs[0]["time"], "parts": [*written, errors]}


def page(calls: list[tuple[str, Call]], reports: list[tuple[str, Report]], rows: list[LogRow]) -> str:
    ordered = sorted(((_call(path, call), call) for path, call in calls), key=lambda pair: _by_deadline(pair[0]))
    opening = {place: call.opening.date for place, (_, call) in enumerate(ordered) if call.opening is not None}
    runs = _runs(rows)
    data: Block = {
        "words": WORDS,
        "views": VIEWS,
        "states": STATES,
        "groups": GROUP_ENTRIES,
        "soon": SOON,
        "calls": [entry for entry, _ in ordered],
        "by_opening": sorted(opening, key=lambda place: opening[place]),
        "reports": [_report(path, report) for path, report in sorted(reports, key=_by_published)],
        "runs": runs,
        "last_run": _last_run(runs),
        "log": address(LOG.as_posix()),
        "site": SITE,
    }
    # A fact is written as its fields, by name.
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"), default=dataclasses.asdict)
    return TEMPLATE.read_text(encoding="utf-8").replace(DATA, text.replace("<", "\\u003c"), 1)
