import datetime as dt
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from field_monitoring_pipeline.calls import SITE, run
from field_monitoring_pipeline.data.fetch import NO_RECORD, Fetched, Posted, code
from field_monitoring_pipeline.data.reports import HELD, INSTRUCTIONS
from field_monitoring_pipeline.data.store import PAGE, Saved, found_item, saved, store, store_reading
from field_monitoring_pipeline.data.tags import read_topic_list
from field_monitoring_pipeline.presentation.publish import address
from field_monitoring_pipeline.presentation.write import report_card
from tests.presentation.block import data_of
from tests.samples import FETCHED, KEY, NEXT_DAY, REASON, REPORT, STATUS, Reads, files, log, portal

GOOD = "reports/2026-09-08-ark-solves-data-for-smallholder-farmers-1a2b3c4d5e.md"
BROKEN = "reports/2026-09-08-ark-solves-an-older-shape-6f7a8b9c0d.md"
UNKNOWN = "reports/2026-09-08-ark-solves-unknown-instructions-1f2e3d4c5b.md"
# A report whose card is kept and whose copy never was.
NEVER = "https://example.org/never-saved"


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
    assert [row[:REASON] for row in rows[-3:-1]] == [
        ["", "", "", "", address(name), NEXT_DAY, "left out of the feed"] for name in (BROKEN, UNKNOWN)
    ]
    # The report shown has no copy stored beside it, so its format is not stated, and the log says why.
    unstated = f"not stated: a format; no copy of {REPORT.identifier} is saved"
    assert rows[-1][STATUS:] == ["no format stated", unstated]
    # Its row names the report as every item's row does; a report card names no source.
    assert rows[-1][:STATUS] == [
        code(REPORT.identifier),
        "",
        REPORT.identifier,
        REPORT.title,
        REPORT.link,
        NEXT_DAY,
    ]
    shown = data_of((tmp_path / SITE / PAGE).read_text(encoding="utf-8"))
    assert sorted(entry["card"] for entry in shown["calls"]) == [address(name) for name in calls]
    assert [entry["card"] for entry in shown["reports"]] == [address(GOOD)]
    # Every row of the log, this run's left out rows among them.
    assert sum(len(each["rows"]) for each in shown["runs"]) == len(rows) - 1
    assert [row["shown"] for row in shown["runs"][0]["rows"]][-3:] == [
        *["Left out of the feed"] * 2,
        "No format stated",
    ]
    assert capsys.readouterr().out.endswith(
        f"\nFeed: {len(calls) + 1} cards, 2 left out\n"
        f"Page: {len(calls)} calls, 1 report, {len(rows) - 1} log rows\n"
        f"{BROKEN}: {rows[-3][REASON]}\n{UNKNOWN}: {rows[-2][REASON]}\n{REPORT.identifier}: {unstated}\n"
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


def test_a_calls_run_shows_each_report_s_format_by_the_copy_its_text_was_read_from(
    tmp_path: Path, watch_list: Path, topic_list: Path
) -> None:
    data, day = tmp_path / "data", FETCHED.date()
    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    # A report found in an EU call is read from the portal's record of the call.
    [eu, *_] = saved(data, "calls")
    # A call page with no record, set aside, so the run reads nothing new.
    page = "https://eiti.org/call-for-proposals/example"
    store(data, "calls", "eiti", Fetched(page, page, "A call", NO_RECORD), b"<html></html>", FETCHED)
    store_reading(data, Saved("eiti", page, "A call", page, day), FETCHED, "set aside", "no phrase")
    post, pdf = "https://data.org/stories/one/", "https://example.org/report.pdf"
    store(data, "reports", "wordpress", Fetched(post, post, "One", Posted("wordpress", {})), b"<html></html>", FETCHED)
    store(data, "reports", "links", Fetched(pdf, pdf, pdf, NO_RECORD), b"%PDF-1.7", FETCHED)
    in_page = found_item(Saved("eiti", page, "A call", page, day), "reports", 1, "A report", day).identifier
    # A report of its own whose address is the one a second report found in the call page would have.
    own = found_item(Saved("eiti", page, "A call", page, day), "reports", 2, "A report", day).identifier
    store(data, "reports", "links", Fetched(own, own, own, NO_RECORD), b"%PDF-1.7", FETCHED)
    # Each report by its identifier: the instructions word its card holds, and the format the page shows.
    formats = {
        post: (INSTRUCTIONS, "Web page"),
        pdf: (INSTRUCTIONS, "PDF"),
        found_item(eu, "reports", 1, "A report", day).identifier: (HELD, "Source's record"),
        in_page: (HELD, "Web page"),
        own: (INSTRUCTIONS, "PDF"),
        NEVER: (INSTRUCTIONS, None),
    }
    (data / "reports").mkdir()
    for order, (identifier, (instructions, _)) in enumerate(formats.items()):
        card = report_card(REPORT.model_copy(update={"identifier": identifier, "instructions": instructions}))
        (data / "reports" / f"report-{order}.md").write_text(card, encoding="utf-8", newline="\n")
    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED + dt.timedelta(days=1), KEY) == 0
    shown = data_of((tmp_path / SITE / PAGE).read_text(encoding="utf-8"))
    assert {entry["identifier"]: entry["format"] for entry in shown["reports"]} == {
        identifier: shown_format for identifier, (_, shown_format) in formats.items()
    }
    # The help's topics are the run's own topic list, not another.
    [topics] = [section for section in shown["help"]["sections"] if section["name"] == "Topics"]
    listed = read_topic_list(topic_list, ()).topics
    assert [line["word"] for line in topics["parts"][0]["lines"]] == [entry.shown for entry in listed.values()]
    # Every run that meets the report writes its row, as for any fault: a later run that finds the same reason writes
    # a second one. The row is an item's row, named by its code and written from the report's card.
    later = FETCHED + dt.timedelta(days=2)
    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, later, KEY) == 0
    reason = f"not stated: a format; no copy of {NEVER} is saved"
    assert [row for row in log(data) if row[STATUS] == "no format stated"] == [
        [code(NEVER), "", NEVER, REPORT.title, REPORT.link, stamp, "no format stated", reason]
        for stamp in (NEXT_DAY, later.isoformat())
    ]


def test_a_calls_run_reads_the_log_and_lists_a_card_folder_as_often_for_many_reports_as_for_one(
    tmp_path: Path, watch_list: Path, topic_list: Path, reads: Reads
) -> None:
    measured: list[dict[str, int]] = []
    for number in (1, 3):
        data = tmp_path / str(number)
        (data / "reports").mkdir(parents=True)
        for order in range(number):
            post = f"https://data.org/stories/{order}/"
            store(data, "reports", "wordpress", Fetched(post, post, "One", Posted("wordpress", {})), b"<html>", FETCHED)
            card = report_card(REPORT.model_copy(update={"identifier": post}))
            (data / "reports" / f"report-{order}.md").write_text(card, encoding="utf-8", newline="\n")
        with reads(data) as counts, portal() as client:
            assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 0
        measured.append(dict(counts))
    assert measured[0] == measured[1]
    assert measured[0]["log"] and measured[0]["listings"]
