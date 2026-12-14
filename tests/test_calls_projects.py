"""A projects run: each funder's projects from IATI's open files, the reports they link, then each held document.

Scripted files and model answers only. The stand-in answers IATI's list of files, the funders' files, the linked
reports' download addresses and the model's address, and refuses any other request, so a run that fetched a call
source or a report a set-aside project links would fail; the first test's list of what was fetched catches a report
downloaded a second time.
"""

import datetime as dt
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx2
import pytest

from field_monitoring_pipeline.calls import run
from field_monitoring_pipeline.data import fetch as fetching
from field_monitoring_pipeline.data import iati
from field_monitoring_pipeline.data.fetch import NO_RECORD, Fetched, code
from field_monitoring_pipeline.data.models import FoundProject, IatiProject
from field_monitoring_pipeline.data.record import read_card
from field_monitoring_pipeline.data.store import cards, saved, store_project
from tests.samples import (
    FETCHED,
    FROM,
    ITEM,
    KEY,
    STATUS,
    files,
    kept,
    log,
    pdf,
    rows_from,
    rows_stored,
)
from tests.samples_projects import (
    ANSWERS,
    ASIDE,
    ASIDE_PROJECT,
    BUDGETS,
    CALL,
    EVALUATION,
    FAILING_FILE,
    FOUND_TITLE,
    HELD_ROWS,
    KEPT,
    KEPT_PROJECT,
    OTHER_FILE,
    OWN_FILE,
    PROJECTS,
    RESULTS,
    RESULTS_TEXT,
    THIRD,
    THIRD_RESULTS,
    TRAINING,
    activities,
    document,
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


# The first row a projects run writes: the log's rows before it are its header and the documents stored for these tests.
FIRST_ROW = rows_stored(held_three)


def error(status: str, url: str) -> str:
    kind = "Server" if status.startswith("5") else "Client"
    return (
        f"httpx2.HTTPStatusError: {kind} error '{status}' for url '{url}'\n"
        f"For more information check: https://developer.mozilla.org/en-US/docs/Web/HTTP/Status/{status[:3]}"
    )


FILE_FAILED = f"{FAILING_FILE}: {error('500 Internal Server Error', FAILING_FILE)}"
NO_COPY = "pub-3: IATI holds no copy, so it is not read"
DOWNLOAD_FAILED = f"{error('404 Not Found', EVALUATION)}\nlinked by {KEPT}"
KEPT_NOTES = "grade: sure; not stated: a place; not stated: a commitment"


def test_a_projects_run_keeps_each_funder_s_projects_saves_the_reports_they_link_and_reads_each_held_document(
    data: Path, lists: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    asked: list[str] = []
    fetched: list[str] = []
    with service(asked, fetched) as client:
        # The failed file and the failed download, each counted.
        assert run("projects", data, *lists, client, FETCHED, KEY) == 2
    assert fetched == [iati.FILES, OWN_FILE, FAILING_FILE, OTHER_FILE, iati.download(RESULTS), EVALUATION]
    assert rows_from(data, FIRST_ROW) == [
        (KEPT, "project saved", ""),
        (ASIDE, "project saved", ""),
        ("", "failed", f"2 projects, 2 new, 1 files failed; {FILE_FAILED}; {NO_COPY}"),
        ("", "nothing new", "0 projects, 0 new, 0 files failed"),
        (KEPT, "record written", KEPT_NOTES),
        (ASIDE, "set aside", "no phrase of the topic list in the title, labels and sector names or the descriptions"),
        (RESULTS, "report saved", ""),
        (EVALUATION, "failed", DOWNLOAD_FAILED),
        *HELD_ROWS,
    ]
    assert len(asked) == 3
    # The report a project links comes from the run's own source, so the projects run does not read it.
    assert not any(RESULTS_TEXT in content for content in asked)
    assert capsys.readouterr().out == (
        "Example funder projects: 2 projects, 2 new, 1 files failed\n"
        f"{FILE_FAILED}\n"
        f"{NO_COPY}\n"
        "Other funder projects: 0 projects, 0 new, 0 files failed\n"
        "Read: 2 projects, 1 record written, 1 set aside, 0 no date stated, 0 failed\n"
        "Linked reports: 1 failed\n"
        f"{EVALUATION}: {DOWNLOAD_FAILED}\n"
        "Held documents: 3 read, 1 record written, 0 failed\n"
    )
    read = [(path, read_card("projects", text)) for path, text in cards(data, "projects")]
    made = {project.identifier: (path, project) for path, project in read}
    assert set(made) == {KEPT, f"{CALL}#projects-1"}
    # Each record is in its source's folder: the funder's, and the held call's.
    kept_path, kept_project = made[KEPT]
    found_path, found = made[f"{CALL}#projects-1"]
    assert kept_path.startswith("projects/example-funder/")
    assert found_path.startswith("projects/eiti/")
    assert isinstance(kept_project, IatiProject)
    assert isinstance(found, FoundProject)
    assert (kept_project.link, [each.url for each in kept_project.documents]) == (
        iati.link(KEPT),
        [RESULTS, EVALUATION, "https://example.org/plan.pdf"],
    )
    assert (found.title, found.instructions) == (FOUND_TITLE, "projects-held-v1")
    # The linked report is saved in the funder's folder by its own link, with IATI's record of it beside its file.
    raw = data / "raw" / "example-funder"
    assert {path.name for path in raw.iterdir() if path.name.startswith(code(RESULTS))} == {
        f"{code(RESULTS)}.pdf",
        f"{code(RESULTS)}.iati.json",
    }
    assert [item.identifier for item in saved(data, "reports")] == [TRAINING, RESULTS]
    assert KEY.encode() not in b"".join(files(data).values())
    # Run again: nothing is stored or read a second time; the funders' rows are added, and the failed download is
    # tried again.
    before = len(log(data))
    stored = kept(data)
    fetched.clear()
    with service(asked, fetched) as client:
        assert run("projects", data, *lists, client, FETCHED, KEY) == 2
    assert rows_from(data, before) == [
        ("", "failed", f"2 projects, 0 new, 1 files failed; {FILE_FAILED}; {NO_COPY}"),
        ("", "nothing new", "0 projects, 0 new, 0 files failed"),
        (EVALUATION, "failed", DOWNLOAD_FAILED),
    ]
    assert f"{FILE_FAILED}\n{NO_COPY}\n" in capsys.readouterr().out
    assert (len(asked), fetched) == (3, [iati.FILES, OWN_FILE, FAILING_FILE, OTHER_FILE, EVALUATION])
    assert kept(data) == stored


NO_START, OLD_START, RECENT_START = "XM-1-0004", "XM-1-0005", "XM-1-0006"


def no_end(identifier: str, status: str, dates: str) -> str:
    # A project that gives no end, with the kept project's topics.
    return (
        f'<iati-activity xml:lang="en"><iati-identifier>{identifier}</iati-identifier>'
        '<reporting-org ref="XM-1"/><title><narrative>Data journalism for county budgets</narrative></title>'
        f'<description type="1"><narrative>{BUDGETS}</narrative></description><activity-status code="{status}"/>'
        f"{dates}</iati-activity>"
    )


NO_END_PROJECTS = activities(
    no_end(NO_START, "4", ""),
    no_end(OLD_START, "2", '<activity-date type="2" iso-date="2017-12-01"/>'),
    # Closed, and started within the 24 months, so it ended within them.
    no_end(RECENT_START, "4", '<activity-date type="1" iso-date="2025-08-01"/>'),
)


def test_a_project_that_gives_no_end_and_did_not_start_within_24_months_gets_one_no_date_stated_row_and_no_record(
    data: Path, lists: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    answers = {**ANSWERS, OWN_FILE: httpx2.Response(200, content=NO_END_PROJECTS)}
    with service([], [], answers) as client:
        assert run("projects", data, *lists, client, FETCHED, KEY) == 1
    assert rows_from(data, FIRST_ROW) == [
        (NO_START, "project saved", ""),
        (OLD_START, "project saved", ""),
        (RECENT_START, "project saved", ""),
        ("", "failed", f"3 projects, 3 new, 1 files failed; {FILE_FAILED}; {NO_COPY}"),
        ("", "nothing new", "0 projects, 0 new, 0 files failed"),
        (NO_START, "no date stated", "not stated: an end date; not stated: a start date"),
        (
            OLD_START,
            "no date stated",
            "not stated: an end date; its start, 2017-12-01, is more than 24 months before the run's day",
        ),
        (RECENT_START, "record written", KEPT_NOTES),
        *HELD_ROWS,
    ]
    assert "Read: 3 projects, 1 record written, 0 set aside, 2 no date stated, 0 failed\n" in capsys.readouterr().out
    read = [read_card("projects", text) for _, text in cards(data, "projects")]
    assert [each.identifier for each in read if isinstance(each, IatiProject)] == [RECENT_START]
    # Run again: no project is stored or read a second time, so no row is written again.
    before = len(log(data))
    with service([], [], answers) as client:
        assert run("projects", data, *lists, client, FETCHED, KEY) == 1
    assert rows_from(data, before) == [
        ("", "failed", f"3 projects, 0 new, 1 files failed; {FILE_FAILED}; {NO_COPY}"),
        ("", "nothing new", "0 projects, 0 new, 0 files failed"),
    ]


def test_a_failed_iati_list_gives_each_funder_its_failed_row_and_the_saved_projects_and_held_documents_are_read(
    data: Path, lists: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    whole = ET.tostring(next(ET.fromstring(PROJECTS).iter("iati-activity")), encoding="unicode")
    store_project(data, "example-funder", Fetched(KEPT, iati.link(KEPT), "A grant", NO_RECORD), whole, FETCHED)
    fetched: list[str] = []
    with service([], fetched, {**ANSWERS, iati.FILES: httpx2.Response(500)}) as client:
        assert run("projects", data, *lists, client, FETCHED, KEY) == 2
    failed = error("500 Internal Server Error", iati.FILES)
    assert rows_from(data, FIRST_ROW) == [
        (KEPT, "project saved", ""),
        ("", "failed", failed),
        ("", "failed", failed),
        (KEPT, "record written", KEPT_NOTES),
        *HELD_ROWS,
    ]
    assert fetched == [iati.FILES]
    assert f"IATI's list of files: {failed}\n" in capsys.readouterr().out


def two_funders(data: Path, lists: tuple[Path, Path], first: str) -> list[tuple[str, str]]:
    # One project two funders' files gave, each funder's copy stored, the first one as given; then a run with IATI's
    # list failed reads the saved copies. The rows about the project, each by its copy's source and its status.
    for source, copy in (("example-funder", first), ("other-funder", KEPT_PROJECT)):
        store_project(data, source, Fetched(KEPT, iati.link(KEPT), "A grant", NO_RECORD), copy, FETCHED)
    with service([], [], {**ANSWERS, iati.FILES: httpx2.Response(500)}) as client:
        run("projects", data, *lists, client, FETCHED, KEY)
    return [(row[FROM], row[STATUS]) for row in log(data) if row[ITEM] == KEPT]


def test_a_project_two_funders_gave_is_read_once(
    data: Path, lists: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    assert two_funders(data, lists, KEPT_PROJECT) == [
        ("example-funder", "project saved"),
        ("other-funder", "project saved"),
        ("example-funder", "record written"),
    ]
    # The copy skipped is not counted.
    assert "Read: 1 project, 1 record written, 0 set aside, 0 no date stated, 0 failed\n" in capsys.readouterr().out


def test_a_project_two_funders_gave_is_read_from_the_second_copy_when_the_first_cannot_be_read(
    data: Path, lists: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    # The first funder's copy gives a budget that is not a number.
    unreadable = KEPT_PROJECT.replace(
        "</iati-activity>", '<budget><value currency="USD">a</value></budget></iati-activity>'
    )
    assert two_funders(data, lists, unreadable) == [
        ("example-funder", "project saved"),
        ("other-funder", "project saved"),
        ("example-funder", "failed"),
        ("other-funder", "record written"),
    ]
    assert "Read: 2 projects, 1 record written, 0 set aside, 0 no date stated, 1 failed\n" in capsys.readouterr().out


def test_a_project_two_funders_gave_is_read_from_the_second_copy_when_the_first_is_set_aside(
    data: Path, lists: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    # The first funder's copy holds no phrase of the topic list: a title of roads and no description.
    roads = KEPT_PROJECT.replace("Data journalism for county budgets", "Roads for the example country").replace(
        f'<description type="1"><narrative>{BUDGETS}</narrative></description>', ""
    )
    assert two_funders(data, lists, roads) == [
        ("example-funder", "project saved"),
        ("other-funder", "project saved"),
        ("example-funder", "set aside"),
        ("other-funder", "record written"),
    ]
    assert "Read: 2 projects, 1 record written, 1 set aside, 0 no date stated, 0 failed\n" in capsys.readouterr().out


def test_a_copy_changed_to_one_that_cannot_be_read_fails_its_project_and_the_next_project_s_reports_are_read(
    data: Path, lists: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    third = (
        f'<iati-activity xml:lang="en"><iati-identifier>{THIRD}</iati-identifier><reporting-org ref="XM-1"/>'
        '<title><narrative>Data journalism for city councils</narrative></title><activity-status code="2"/>'
        '<activity-date type="2" iso-date="2025-01-15"/>'
        + document(THIRD_RESULTS, "A08", "Councils results")
        + "</iati-activity>"
    )
    with service([], []) as client:
        assert run("projects", data, *lists, client, FETCHED, KEY) == 2
    assert run_rows_of(data, KEPT) == ["project saved", "record written"]
    # The week after, IATI's copy of the first project gives a budget that is not a number.
    changed = KEPT_PROJECT.replace(
        "</iati-activity>", '<budget><value currency="USD">a</value></budget></iati-activity>'
    )
    answers = {**ANSWERS, OWN_FILE: httpx2.Response(200, content=activities(changed, ASIDE_PROJECT, third))}
    before = len(log(data))
    capsys.readouterr()
    fetched: list[str] = []
    with service([], fetched, answers) as client:
        # The failed file, the project that cannot be read and the third project's failed download.
        assert run("projects", data, *lists, client, FETCHED + dt.timedelta(weeks=1), KEY) == 3
    [(identifier, status, reason)] = [row for row in rows_from(data, before) if row[0] == KEPT]
    assert (identifier, status) == (KEPT, "failed")
    assert "'a', which is not a number" in reason
    assert reason.endswith("\nread for its linked reports")
    out = capsys.readouterr().out
    assert f"{KEPT}: {reason}\n" in out
    assert "Linked reports: 1 failed\n" in out
    # The first project's reports are not asked for again; the third project's are.
    assert EVALUATION not in fetched
    assert fetched[-1] == THIRD_RESULTS


def run_rows_of(data: Path, identifier: str) -> list[str]:
    return [row[STATUS] for row in log(data) if row[ITEM] == identifier]


def test_a_linked_report_larger_than_github_keeps_fails_naming_its_size_and_no_file_is_written(
    data: Path, lists: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    size = len(pdf(RESULTS_TEXT))
    monkeypatch.setattr(fetching, "LARGEST", size - 1)
    with service([], []) as client:
        # The report too large, beside the scripted failing file and missing evaluation.
        assert run("projects", data, *lists, client, FETCHED, KEY) == 3
    too_large = (
        f"field_monitoring_pipeline.data.fetch.TooLargeError: the file is {size} bytes, larger than the {size - 1} "
        f"bytes GitHub keeps\nlinked by {KEPT}"
    )
    assert (RESULTS, "failed", too_large) in rows_from(data, FIRST_ROW)
    assert not any(path.name.startswith(code(RESULTS)) for path in (data / "raw" / "example-funder").iterdir())


def test_a_project_stored_before_a_stop_and_given_no_row_is_stored_again_once(
    data: Path, lists: tuple[Path, Path]
) -> None:
    # A run stopped while writing the project's stored copy, before its row: the copy is there, cut short.
    record = data / "raw" / "example-funder" / f"{code(KEPT)}.xml"
    record.parent.mkdir()
    record.write_text("<iati-activity>", encoding="utf-8")
    with service([], []) as client:
        assert run("projects", data, *lists, client, FETCHED, KEY) == 2
    whole = next(ET.fromstring(PROJECTS).iter("iati-activity"))
    assert record.read_text(encoding="utf-8") == ET.tostring(whole, encoding="unicode")
    assert run_rows_of(data, KEPT) == ["project saved", "record written"]
    assert [read_card("projects", text).identifier for _, text in cards(data, "projects")].count(KEPT) == 1


def test_a_reports_run_reads_the_report_a_project_links_and_gives_it_iati_s_type(
    data: Path, lists: tuple[Path, Path]
) -> None:
    with service([], []) as client:
        assert run("projects", data, *lists, client, FETCHED, KEY) == 2
    asked: list[str] = []
    with service(asked, []) as client:
        assert run("reports", data, *lists, client, FETCHED, KEY) == 0
    assert any(RESULTS_TEXT in content for content in asked)
    reports = [read_card("reports", text) for _, text in cards(data, "reports")]
    # The model named both "annual report"; the linked one takes its type from IATI's category, results.
    assert {report.identifier: report.type for report in reports} == {
        TRAINING: "annual report",
        RESULTS: "project results report",
    }


def test_a_sector_code_the_copy_kept_beside_the_topic_list_does_not_hold_is_noted_on_the_record(
    data: Path, lists: tuple[Path, Path]
) -> None:
    # IATI's sector list names 15152; the copy written beside this run's topic list holds 15153 alone.
    coded = KEPT_PROJECT.replace("</iati-activity>", '<sector vocabulary="1" code="15152"/></iati-activity>')
    with service([], [], {**ANSWERS, OWN_FILE: httpx2.Response(200, content=activities(coded))}) as client:
        assert run("projects", data, *lists, client, FETCHED, KEY) == 2
    noted = "sector code 15152 is not on the sector list kept"
    assert (KEPT, "record written", KEPT_NOTES.replace("; ", f"; {noted}; ", 1)) in rows_from(data, FIRST_ROW)
