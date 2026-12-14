"""The dashboard page's own words: its views, a call's states, the names it gives the types and the kinds of file,
and every word the page shows that no card or log row gives. A topic is shown by the words the topic list gives it under its name. The search hints name the fields each search
searches, from the one list of those fields. What the words mean is in `page_help.py`.
"""

from typing import Literal, TypedDict
from urllib.parse import urlsplit

from field_monitoring_pipeline.data.models import CallType, ReportType
from field_monitoring_pipeline.data.reports import NAMES
from field_monitoring_pipeline.data.settings import TopicList
from field_monitoring_pipeline.data.store import Copy
from field_monitoring_pipeline.presentation.write import CALL_LABELS, PUBLISHED, label, stated

type State = Literal["open", "forthcoming", "closed"]
# The mark styles the template's style sheet defines, each by the name of its colour; a mark with no style is plain.
type Style = Literal["ok", "sk", "pu", "wa", "er", "mu"]
COLOURS: dict[Style, str] = {"ok": "Green", "sk": "Blue", "pu": "Purple", "wa": "Amber", "er": "Red", "mu": "Grey"}
# The initiative's site, by its address; the page names it by its host.
SITE = "https://civicliteraci.es"
# The fields a call's and a report's search searches: the entry's own, each by the name its hint gives it, then facts
# by their names.
CALL_FIELDS = {"title": "title", "identifier": "code"}
REPORT_FIELDS = {"title": "title"}
CALL_SEARCHED = ("funder", "budget", "summary", "eligibility", "area")
REPORT_SEARCHED = tuple(NAMES)
# A deadline this many days away or fewer is marked in this style, the nearest window first; the first that holds is
# used, and a deadline beyond the last is plain.
SOON: list[tuple[int, Style]] = [(7, "er"), (30, "wa")]
# A report published this many days ago or fewer is new, and marked in this style.
FRESH: tuple[int, Style] = (30, "pu")
# The deadline filter's choices: the calls closing within this many days.
WINDOWS: list[tuple[int, str]] = [(30, "Within 30 days"), (90, "Within 90 days"), (365, "Within a year")]
# How long ago a report was published: under this many days (none for any number), counted in units of this many
# days, with the word for one unit and for any other number. A report published on the reader's day is "today".
AGES: list[tuple[int | None, float, str, str]] = [
    (31, 1, "day", "days"),
    (365, 30.4, "month", "months"),
    (None, 365, "year", "years"),
]
# The log rows' fields the log search searches, each by the name its hint gives it.
LOG_SEARCHED = {"text": "title", "href": "address", "identifier": "code", "reason": "reason"}


class Limits(TypedDict):
    # How much a closed card shows: topics, log rows, and the characters of a reason before "see more" is offered;
    # and how many cards of each kind the overview shows.
    topics: int
    rows: int
    reason: int
    cards: int


LIMITS: Limits = {"topics": 2, "rows": 4, "reason": 90, "cards": 5}
# Each type a call or a report can have, by the name the page gives it.
TYPE_NAMES: dict[CallType | ReportType, str] = {
    "grant": "Grant",
    "tender": "Tender",
    "rfp": "Request for proposals",
    "eoi": "Expression of interest",
    "framework": "Framework agreement",
    "fellowship": "Fellowship",
    "prize": "Prize",
    "training": "Training",
    "post": "Teaching post",
    "call for papers": "Call for papers",
    "other": "Other",
    "project results report": "Project results report",
    "evaluation": "Evaluation",
    "annual report": "Annual report",
    "research or case study": "Research or case study",
}


def topic_shown(key: str, listed: TopicList) -> str:
    # A topic by the words the page shows it by, which the topic list gives it under its name, its key. A card keeps
    # the topics of the day it was made, so a topic no longer on the list is shown by its key, as the list wrote it.
    return entry.shown if (entry := listed.topics.get(key)) else key


def format_name(kept: Copy) -> str:
    # A report's format, by how the copy its text was read from is kept. A post is a web page, and so is a download
    # whose first bytes are not a PDF, an old Office file or a zip, as the store keeps it.
    match kept:
        case "wordpress" | "feed" | "html":
            return "Web page"
        case "pdf":
            return "PDF"
        case "docx" | "doc":
            return "Word file"
        case "xlsx":
            return "Spreadsheet"
        case "zip":
            return "Packed file"
        case "record":
            return "Source's record"


def _hint(*names: str) -> str:
    return f"Search {', '.join(names)}"


class View(TypedDict):
    key: str
    name: str
    title: str
    text: str


class StateEntry(TypedDict):
    key: State
    name: str
    style: Style


class Words(TypedDict):
    name: str
    mark: str
    help: str
    close: str
    search_all: str
    calls_by_deadline: str
    newest_reports: str
    all_calls: str
    all_reports: str
    search_calls: str
    search_calls_label: str
    search_reports: str
    search_reports_label: str
    search_log: str
    full_log: str
    project: str
    initiative: str
    site: str
    not_stated: str
    all: str
    day: str
    days: str
    today: str
    ago: str
    call: str
    calls: str
    report: str
    reports: str
    row: str
    rows: str
    run: str
    runs: str
    shown: str
    choice: str
    in_runs: str
    next: str
    newest_published: str
    tile_open: str
    tile_reports: str
    none_upcoming: str
    no_reports: str
    no_call_found: str
    no_report_found: str
    no_call_match: str
    no_report_match: str
    no_view_rows: str
    no_run: str
    topics: str
    the_card: str
    log_rows: str
    last_run: str
    log_link: str
    new: str
    see_more: str
    see_less: str
    see_details: str
    see_rows: str
    more_row: str
    more_rows: str
    status: str
    type: str
    topic: str
    funder: str
    deadline: str
    budget: str
    stated: str
    organisation: str
    year_published: str
    format: str
    show: str
    item: str
    clear_filters: str


# A count is the number, then the word for one or the word for any other number, as `layout.counted` gives a count;
# "{}" is where the script puts a count, a day or a name. A filter's choice is its name, then its count, as "choice"
# gives them.
WORDS: Words = {
    "name": "Fieldbook",
    "mark": "cli",
    "help": "Help: what the words and colours mean",
    "close": "Close",
    "search_all": "Search calls and reports",
    "calls_by_deadline": "Calls by deadline",
    "newest_reports": "Newest reports",
    "all_calls": "All calls",
    "all_reports": "All reports",
    "search_calls": _hint(*CALL_FIELDS.values(), *(CALL_LABELS[name].lower() for name in CALL_SEARCHED)),
    "search_calls_label": "Search calls",
    "search_reports": _hint(*REPORT_FIELDS.values(), *(NAMES[name] for name in REPORT_SEARCHED)),
    "search_reports_label": "Search reports",
    "search_log": _hint(*LOG_SEARCHED.values()),
    "full_log": "Full log (CSV)",
    "project": "A project of the",
    "initiative": "Civic Literacy Initiative",
    "site": urlsplit(SITE).netloc,
    "not_stated": label(stated(None)),
    "all": "All",
    "day": "day",
    "days": "days",
    "today": "today",
    "ago": "{} ago",
    "call": "call",
    "calls": "calls",
    "report": "report",
    "reports": "reports",
    "row": "row",
    "rows": "rows",
    "run": "run",
    "runs": "runs",
    "shown": "{} of {}",
    "choice": "{} ({})",
    "in_runs": "{}, in {}",
    "next": "next deadline in {}",
    "newest_published": "newest published {}",
    "tile_open": "Open calls",
    "tile_reports": "Report cards",
    "none_upcoming": "No open or forthcoming call.",
    "no_reports": "No report card yet.",
    "no_call_found": "No call matches.",
    "no_report_found": "No report matches.",
    "no_call_match": "No call matches. Try another word, or clear the filters.",
    "no_report_match": "No report matches. Try another word, or clear the filters.",
    "no_view_rows": "No row matches. Try another word, or clear the filters.",
    "no_run": "no run in the log yet",
    "topics": "Topics",
    "the_card": "The card",
    "log_rows": "Its log rows",
    "last_run": "last run",
    "log_link": "log",
    "new": "New",
    "see_more": "See more",
    "see_less": "See less",
    "see_details": "See details",
    "see_rows": "See more ({})",
    "more_row": "more row",
    "more_rows": "more rows",
    "status": "Status",
    "type": "Type",
    "topic": "Topic",
    "funder": CALL_LABELS["funder"],
    "deadline": CALL_LABELS["deadline"],
    "budget": CALL_LABELS["budget"],
    "stated": "Stated",
    "organisation": label(NAMES["organisation"]),
    "year_published": f"Year {PUBLISHED.lower()}",
    "format": "Format",
    "show": "Show",
    "item": "Item",
    "clear_filters": "Clear filters",
}
# The views, the first shown when the page opens; each key is the id of the template's section for that view.
VIEWS: list[View] = [
    {
        "key": "ov",
        "name": "Overview",
        "title": "Fieldbook",
        "text": "CLI's memory of the field: it collects funding calls every morning and reports every week, so "
        "nothing the field publishes is lost.",
    },
    {
        "key": "calls",
        "name": "Calls",
        "title": "Calls",
        "text": "Every funding call Fieldbook keeps, by deadline, the earliest first, then the calls that stay open. "
        "Open one to see each fact with the call's own sentence.",
    },
    {
        "key": "reports",
        "name": "Reports",
        "title": "Reports",
        "text": "Reports organisations publish about their own work, read every week. Newest first.",
    },
    {
        "key": "log",
        "name": "Log",
        "title": "Log",
        "text": "Every try, every failure and every item set aside, with its reason. Nothing is hidden: a failed "
        "item is tried again on the next run, and a card left out stays out until it is fixed.",
    },
]
STATES: list[StateEntry] = [
    {"key": "open", "name": "Open", "style": "ok"},
    {"key": "forthcoming", "name": "Forthcoming", "style": "sk"},
    {"key": "closed", "name": "Closed", "style": "mu"},
]
