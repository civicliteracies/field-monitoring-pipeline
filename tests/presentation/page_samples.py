"""The cards, the log rows and the probes the page script's tests share, on a fixed day.

The day is 9 December 2026. The calls close 5, 18 and 40 days later, the second opening on the day, one opens in 10
days, and one has closed; the third is a tender, the second has one topic, and the fourth names no funder and no
budget. The reports were published on the day, the day before, 45 and 400 days before, and on no stated day; the
second has another topic, the third another organisation, the fourth is an evaluation, and the last names no
organisation.
"""

import datetime as dt
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from field_monitoring_pipeline.data.models import Call, Deadline, Named, Opening, Quoted, Report, Topic
from field_monitoring_pipeline.data.store import Copy, LogRow
from tests.presentation.block import built
from tests.presentation.page_script import run_script
from tests.presentation.test_dashboard import row
from tests.samples import CALL, REPORT

DAY = dt.date(2026, 12, 9)
TOPICS = tuple(Topic(name=name, mark="primary") for name in ("open-data", "transparency", "civic-tech"))


def quoted(value: str) -> Quoted:
    return Quoted(value=value, quote="A sentence.", found=True)


def a_call(number: int, closes: int, opens: int | None = None, **update: Any) -> tuple[str, Call]:
    opening = None if opens is None else Opening(date=DAY + dt.timedelta(opens), quote="Opens.", found=True)
    deadline = Deadline(date=DAY + dt.timedelta(closes), quote="Closes.", found=True)
    call = CALL.model_copy(
        update={
            "identifier": f"call-{number}",
            "opening": opening,
            "deadline": deadline,
            "topics": TOPICS,
            "funder": Named(name="Example Fund", found=True),
        }
        | update
    )
    return f"calls/call-{number}.md", call


def a_report(number: int, days: int | None, **update: Any) -> tuple[str, Report]:
    published = None if days is None else DAY - dt.timedelta(days)
    return f"reports/report-{number}.md", REPORT.model_copy(
        update={"identifier": f"report-{number}", "published": published} | update
    )


CALLS = [
    a_call(1, 5),
    a_call(2, 18, opens=0, topics=TOPICS[:1]),
    a_call(3, 40, type="tender"),
    a_call(4, 100, opens=10, funder=None, budget=None),
    a_call(5, -3),
]
REPORTS = [
    a_report(1, 0),
    a_report(2, 1, topics=TOPICS[2:]),
    a_report(3, 45, organisation=quoted("Other Org")),
    a_report(4, 400, type="evaluation"),
    a_report(5, None, organisation=None),
]
# A row about the first call, so the log button of that call's card opens the log at it.
ROW = row("failed", title="A searched title", link="https://e.org/address")
ROW["identifier"], ROW["reason"] = "call-1", "A searched reason"
ROWS = [ROW]


def probe(
    tmp_path: Path,
    expression: str,
    kept: Mapping[str, Copy | None] | None = None,
    calls: list[tuple[str, Call]] = CALLS,
    reports: list[tuple[str, Report]] = REPORTS,
    rows: list[LogRow] = ROWS,
    block: dict[str, Any] | None = None,
) -> Any:
    # The probe's value on the page built from what is given, or on the block given in its place.
    page = built(calls, reports, rows, kept)
    return run_script(page, (DAY.year, DAY.month, DAY.day), expression, tmp_path, block)


def cards(view: str) -> str:
    # How many cards a list shows.
    return f"el({view!r}).innerHTML.split('<article').length-1"


def log_rows() -> str:
    return "el('ll').innerHTML.split('class=\"lr').length-1"


def chosen(view: str, choices: list[tuple[str, str]]) -> str:
    # How many cards a list shows with each choice set alone: the choice is cleared once its cards are counted.
    return (
        "["
        + ",".join(f"(type({each!r},{value!r}),[{cards(view)},type({each!r},'')][0])" for each, value in choices)
        + "]"
    )
