"""Build a dashboard page with the real topic list, and read back its data block, for the tests that build one."""

import json
import re
from collections.abc import Mapping
from typing import Any

from field_monitoring_pipeline.data.models import Call, Report
from field_monitoring_pipeline.data.store import Copy, LogRow
from field_monitoring_pipeline.data.tags import read_topic_list
from field_monitoring_pipeline.presentation.dashboard import page
from tests.samples import ROOT

LISTED = read_topic_list(ROOT / "config" / "tags.toml", ())


def built(
    calls: list[tuple[str, Call]],
    reports: list[tuple[str, Report]],
    rows: list[LogRow],
    kept: Mapping[str, Copy | None] | None = None,
) -> str:
    # A report kept as no other form is read from a web page.
    pages: dict[str, Copy] = {report.identifier: "html" for _, report in reports}
    return page(calls, reports, rows, pages if kept is None else kept, LISTED)


def data_of(text: str) -> dict[str, Any]:
    found = re.search(r'<script type="application/json" id="data">(.*?)</script>', text, re.DOTALL)
    assert found is not None
    return json.loads(found.group(1))
