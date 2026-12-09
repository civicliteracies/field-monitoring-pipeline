import datetime as dt
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from field_monitoring_pipeline.calls import SITE, run
from field_monitoring_pipeline.data.store import PAGE
from field_monitoring_pipeline.presentation.publish import address
from field_monitoring_pipeline.presentation.write import report_card
from tests.presentation.block import data_of
from tests.samples import FETCHED, KEY, NEXT_DAY, REASON, REPORT, files, log, portal

GOOD = "reports/2026-09-08-ark-solves-data-for-smallholder-farmers-1a2b3c4d5e.md"
BROKEN = "reports/2026-09-08-ark-solves-an-older-shape-6f7a8b9c0d.md"
UNKNOWN = "reports/2026-09-08-ark-solves-unknown-instructions-1f2e3d4c5b.md"


def test_a_calls_run_shows_every_card_it_reads_back_and_every_log_row_and_leaves_out_the_rest(
    tmp_path: Path, watch_list: Path, topic_list: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    capsys.readouterr()
    calls = sorted(name for name in files(data) if name.startswith("calls/"))
    (data / "reports").mkdir()
    (data / GOOD).write_text(report_card(REPORT), encoding="utf-8", newline="\n")
    # A report card in a shape the reader refuses: a type no report has.
    (data / BROKEN).write_text(report_card(REPORT).replace("research or case study", "novel", 1), newline="\n")
    # A report card naming instructions no reading has used.
    (data / UNKNOWN).write_text(report_card(REPORT).replace('"reports-v1"', '"reports-v0"', 1), newline="\n")

    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED + dt.timedelta(days=1), KEY) == 2
    entries = ET.fromstring(files(data)["feed.xml"]).findall("channel/item")
    assert [entry.findtext("link") for entry in entries] == [address(name) for name in [*calls, GOOD]]
    rows = log(data)
    assert [row[:REASON] for row in rows[-2:]] == [
        ["", "", "", "", address(name), NEXT_DAY, "left out of the feed"] for name in (BROKEN, UNKNOWN)
    ]
    shown = data_of((tmp_path / SITE / PAGE).read_text(encoding="utf-8"))
    assert sorted(entry["card"] for entry in shown["calls"]) == [address(name) for name in calls]
    assert [entry["card"] for entry in shown["reports"]] == [address(GOOD)]
    # Every row of the log, this run's left out rows among them.
    assert sum(len(each["rows"]) for each in shown["runs"]) == len(rows) - 1
    assert [row["status"] for row in shown["runs"][0]["rows"]][-2:] == ["left out of the feed"] * 2
    assert capsys.readouterr().out.endswith(
        f"\nFeed: {len(calls) + 1} cards, 2 left out\n"
        f"Page: {len(calls)} calls, 1 report, {len(rows) - 1} log rows\n"
        f"{BROKEN}: {rows[-2][REASON]}\n{UNKNOWN}: {rows[-1][REASON]}\n"
    )
    assert not (data / SITE).exists()


def test_a_run_given_the_current_folder_writes_the_page_beside_it_never_under_it(
    tmp_path: Path, watch_list: Path, topic_list: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "data").mkdir()
    monkeypatch.chdir(tmp_path / "data")
    with portal() as client:
        assert run("calls", Path(), watch_list, topic_list, client, FETCHED, KEY) == 0
    assert (tmp_path / SITE / PAGE).exists()
    assert not (tmp_path / "data" / SITE).exists()
