"""A projects run's reading of the documents already held, after a stop and after a reports run, and how often a
run reads the log and lists a card folder.

Scripted files and model answers only, with the stand-in and the held documents of the projects run's own tests.
"""

import datetime as dt
import sys
from pathlib import Path
from typing import Literal, get_args

import httpx2
import pytest

from field_monitoring_pipeline.calls import run
from field_monitoring_pipeline.data import extract, projects
from field_monitoring_pipeline.data.fetch import NO_RECORD, Fetched
from field_monitoring_pipeline.data.models import Kind
from field_monitoring_pipeline.data.record import record_text
from field_monitoring_pipeline.data.store import (
    LOG,
    cards,
    found_item,
    item_key,
    saved,
    store,
    store_card,
    store_held,
    store_held_answer,
)
from tests.samples import FETCHED, KEY, NONE, card_codes, found_record, log, rows_from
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
    record = record_text(found_record(projects.prepare_held(extract.held_text(PAGE), ()), FOUND, first, lists[1]))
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


# What a run reads, seen through Python's audit events whatever the form of the read: each open of the log for
# reading, and each listing of a kind's card folder or a folder inside it. An audit hook stays for the whole process,
# so it counts only while `watched` holds a data folder.
watched: list[Path] = []
counts = {"log": 0, "listings": 0}


def _count(event: str, args: tuple[object, ...]) -> None:
    if not watched or not isinstance(args[0], str | Path):
        return
    data, path = watched[0], Path(args[0]).resolve()
    if event == "open" and "r" in str(args[1] or "r"):
        counts["log"] += path == data / LOG
    elif event in {"os.scandir", "os.listdir"}:
        counts["listings"] += any(data / kind in (path, *path.parents) for kind in get_args(Kind.__value__))


sys.addaudithook(_count)


def test_a_run_reads_the_log_and_lists_a_card_folder_as_often_for_many_items_as_for_one(
    tmp_path: Path, lists: tuple[Path, Path]
) -> None:
    # Two projects, three held documents and two items found in them, against one of each.
    many, one = held(tmp_path / "many", CALL, SECOND_CALL), tmp_path / "one"
    store(one, "calls", "eiti", Fetched(CALL, CALL, "A call", NO_RECORD), PAGE, FETCHED)
    measured: list[dict[str, int]] = []
    for folder, given in ((many, PROJECTS), (one, activities(KEPT_PROJECT))):
        counts.update(log=0, listings=0)
        watched[:] = [folder.resolve()]
        with service([], [], {**ANSWERS, OWN_FILE: httpx2.Response(200, content=given)}) as client:
            assert run("projects", folder, *lists, client, FETCHED, KEY) == 2
        watched.clear()
        measured.append(dict(counts))
    assert [len(cards(folder, "projects")) for folder in (many, one)] == [3, 2]
    assert measured[0] == measured[1]
    assert measured[0]["log"] and measured[0]["listings"]
