"""The dashboard page's own words: its views, a call's states and every word the page shows that no card or log row
gives. The search hints name the fields each search searches, from the one list of those fields.
"""

from typing import Literal, TypedDict
from urllib.parse import urlsplit

from field_monitoring_pipeline.data.models import NOT_STATED
from field_monitoring_pipeline.data.reports import NAMES
from field_monitoring_pipeline.presentation.write import CALL_LABELS

type State = Literal["open", "forthcoming", "closed"]
# The initiative's site, by its address; the page names it by its host.
SITE = "https://civicliteraci.es"
# The fields a call's and a report's search text holds besides its title: the code, then facts by their names.
CALL_SEARCHED = ("funder", "budget", "summary", "eligibility", "area")
REPORT_SEARCHED = tuple(NAMES)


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


class Words(TypedDict):
    name: str
    mark: str
    calls_by_deadline: str
    newest_reports: str
    all_calls: str
    all_reports: str
    search_calls: str
    search_calls_label: str
    search_reports: str
    search_reports_label: str
    full_log: str
    project: str
    initiative: str
    site: str
    not_stated: str
    all: str
    everything: str
    day: str
    days: str
    next: str
    starts: str
    tile_open: str
    tile_forthcoming: str
    tile_reports: str
    none_upcoming: str
    no_reports: str
    no_call_match: str
    no_report_match: str
    no_item_rows: str
    no_view_rows: str
    no_run: str
    topics: str
    the_card: str
    log_rows: str
    last_run: str
    log_link: str
    filtered: str
    clear: str


# A count of days is the number, then "day" for one and "days" for any other, as `layout.counted` gives a count; "{}"
# is where the script puts a count or a day.
WORDS: Words = {
    "name": "Fieldbook",
    "mark": "cli",
    "calls_by_deadline": "Calls by deadline",
    "newest_reports": "Newest reports",
    "all_calls": "All calls",
    "all_reports": "All reports",
    "search_calls": _hint("title", "code", *(CALL_LABELS[name].lower() for name in CALL_SEARCHED)),
    "search_calls_label": "Search calls",
    "search_reports": _hint("title", *(NAMES[name] for name in REPORT_SEARCHED)),
    "search_reports_label": "Search reports",
    "full_log": "Full log (CSV)",
    "project": "A project of the",
    "initiative": "Civic Literacy Initiative",
    "site": urlsplit(SITE).netloc,
    "not_stated": NOT_STATED,
    "all": "All",
    "everything": "Everything",
    "day": "day",
    "days": "days",
    "next": "next deadline in {}",
    "starts": "opens {}",
    "tile_open": "Open calls",
    "tile_forthcoming": "Forthcoming",
    "tile_reports": "Report cards",
    "none_upcoming": "No open or forthcoming call.",
    "no_reports": "No report card yet.",
    "no_call_match": "No call matches. Try another word, or the All tab.",
    "no_report_match": "No report matches.",
    "no_item_rows": "No row of this item in the log.",
    "no_view_rows": "No row in this view.",
    "no_run": "no run in the log yet",
    "topics": "Topics",
    "the_card": "The card",
    "log_rows": "Its log rows",
    "last_run": "last run",
    "log_link": "log",
    "filtered": "Filtered by:",
    "clear": "Clear filter",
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
    {"key": "open", "name": "Open"},
    {"key": "forthcoming", "name": "Forthcoming"},
    {"key": "closed", "name": "Closed"},
]
