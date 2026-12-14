"""A projects run's reading of the documents already held, after a stop and after a reports run, and how often a
projects run reads the log and lists a card folder.

Scripted files and model answers only, with the stand-in and the held documents of the projects run's own tests.
"""

import datetime as dt
from pathlib import Path
from typing import Literal

import httpx2
import pytest

from field_monitoring_pipeline.calls import run
from field_monitoring_pipeline.data import extract, projects
from field_monitoring_pipeline.data.fetch import NO_RECORD, Fetched
from field_monitoring_pipeline.data.record import record_text
from field_monitoring_pipeline.data.store import (
    cards,
    found_item,
    item_key,
    rows,
    saved,
    store,
    store_card,
    store_held,
    store_held_answer,
    store_run,
)
from tests.samples import FETCHED, KEY, NONE, Reads, card_codes, found_record, log, rows_from
from tests.samples_projects import (
    ANSWERS,
    CALL,
    FOUND,
    FOUND_TITLE,
    GRANT,
    HELD_ROWS,
    KEPT_PROJECT,
    OWN_FILE,
    PAGE,
    PROJECTS,
    SECOND_CALL,
    activities,
    held,
    held_three,
    service,
    written_lists,
)


@pytest.fixture
def lists(tmp_path: Path) -> tuple[Path, Path]:
    return written_lists(tmp_path)


@pytest.fixture
def data(tmp_path: Path) -> Path:
    return held_three(tmp_path / "data")


def test_a_found_project_whose_file_was_written_before_its_row_gets_that_row_and_no_second_file_after_a_stop(
    data: Path, lists: tuple[Path, Path]
) -> None:
    document = saved(data, "calls")[0]
    assert document.identifier == CALL
    store_held_answer(data, "projects", document, FETCHED, "first answer", FOUND)
    # The run stopped after the found project's file, before its row: the file is its own record.
    first = found_item(document, "projects", 1, FOUND_TITLE, FETCHED.date())
    record = record_text(
        found_record(projects.prepare_held(extract.held_text(PAGE), ()), FOUND, first, "projects", lists[1])
    )
    store_card(data, "projects", first, item_key(first), record)
    before = len(log(data))
    asked: list[str] = []
    # A week later, so a second file for the found project would carry another day in its name.
    with service(asked, []) as client:
        assert run("projects", data, *lists, client, FETCHED + dt.timedelta(weeks=1), KEY) == 2
    assert not any(GRANT in content for content in asked)
    assert [row[:2] for row in rows_from(data, before) if row[0].startswith(CALL)] == [
        (first.identifier, "record written"),
        (CALL, "read for projects"),
    ]
    # The found project keeps its one file, as it was: with the funder's project's, two in all.
    assert len(cards(data, "projects")) == 2
    assert record in [text for _, text in cards(data, "projects")]
    codes = card_codes(data, "projects")
    assert len(set(codes)) == len(codes)


@pytest.mark.parametrize(
    ("word", "reason"),
    [
        pytest.param("read", "0 found", id="read for reports"),
        pytest.param("first answer", NONE, id="its reports reading stopped"),
    ],
)
def test_a_document_read_or_stopped_for_reports_is_read_for_projects_with_its_own_rows(
    data: Path, lists: tuple[Path, Path], word: Literal["read", "first answer"], reason: str
) -> None:
    document = saved(data, "calls")[0]
    assert document.identifier == CALL
    if word == "read":
        store_held(data, "reports", document, FETCHED, word, reason)
    else:
        store_held_answer(data, "reports", document, FETCHED, word, reason)
    before = len(log(data))
    asked: list[str] = []
    with service(asked, []) as client:
        assert run("projects", data, *lists, client, FETCHED, KEY) == 2
    # Each kind reads a held document on its own: the reports' rows neither skip it nor stand in for its answer.
    assert any(GRANT in content for content in asked)
    assert [row for row in rows_from(data, before) if row[0].startswith(CALL)] == HELD_ROWS[:3]


def test_a_projects_run_reads_the_log_and_lists_a_card_folder_as_often_for_many_items_as_for_one(
    tmp_path: Path, lists: tuple[Path, Path], reads: Reads
) -> None:
    # Two projects, three held documents and two items found in them, against one of each.
    many, one = held(tmp_path / "many", CALL, SECOND_CALL), tmp_path / "one"
    store(one, "calls", "eiti", Fetched(CALL, CALL, "A call", NO_RECORD), PAGE, FETCHED)
    measured: list[dict[str, int]] = []
    for folder, given in ((many, PROJECTS), (one, activities(KEPT_PROJECT))):
        with (
            reads(folder) as counts,
            service([], [], {**ANSWERS, OWN_FILE: httpx2.Response(200, content=given)}) as client,
        ):
            assert run("projects", folder, *lists, client, FETCHED, KEY) == 2
        measured.append(dict(counts))
    assert [len(cards(folder, "projects")) for folder in (many, one)] == [3, 2]
    assert measured[0] == measured[1]
    assert measured[0]["log"] and measured[0]["listings"]


def test_the_count_of_reads_stops_when_the_counted_block_raises(tmp_path: Path, reads: Reads) -> None:
    store_run(tmp_path, "eiti", "https://eiti.org", FETCHED, "nothing new", "")
    with pytest.raises(LookupError), reads(tmp_path) as counts:
        rows(tmp_path)
        raise LookupError
    # The log is read once more, after the block: the count stays at the one read inside it.
    rows(tmp_path)
    assert counts["log"] == 1
