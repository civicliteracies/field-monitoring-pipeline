"""How the copy a report's text was read from is kept: its own saved copy, or that of the document it was found in.

Whether a report was found in a held document is told by its instructions word alone, so a report of its own whose
address ends like a found item's is still read from its own copy. The log is read once however many reports are asked
about, the copy is the one the source its card was written from saved, and a copy that cannot be told is refused with
the copies found.
"""

import os
from pathlib import Path

import pytest

from field_monitoring_pipeline.data import iati, reports
from field_monitoring_pipeline.data.copies import read_from
from field_monitoring_pipeline.data.fetch import NO_RECORD, Fetched, Posted
from field_monitoring_pipeline.data.models import Report, ReportInstructions
from field_monitoring_pipeline.data.reports import HELD, INSTRUCTIONS
from field_monitoring_pipeline.data.store import LOG, Saved, found_item, store, store_linked, store_reading
from field_monitoring_pipeline.presentation.page_words import format_name
from tests.data.test_store_projects import RECORD
from tests.samples import FETCHED, REPORT, Reads

POST, PDF = "https://data.org/stories/one/", "https://example.org/report.pdf"
CALL = "https://eiti.org/call-for-proposals/example"
PAGE = b"<html></html>"
# The call page as saved, and the first report found in it.
HELD_CALL = Saved("eiti", CALL, "A call", CALL, FETCHED.date())
FOUND = found_item(HELD_CALL, "reports", 1, "A report", FETCHED.date()).identifier


def report(identifier: str, instructions: ReportInstructions = INSTRUCTIONS) -> Report:
    # A report of its own, or one read with the instructions word given, as its card holds it.
    return REPORT.model_copy(update={"identifier": identifier, "instructions": instructions})


def stored(data: Path) -> None:
    store(data, "reports", "wordpress", Fetched(POST, POST, "One", Posted("wordpress", {})), PAGE, FETCHED)
    store(data, "reports", "links", Fetched(PDF, PDF, PDF, NO_RECORD), b"%PDF-1.7", FETCHED)
    store(data, "calls", "eiti", Fetched(CALL, CALL, "A call", NO_RECORD), PAGE, FETCHED)


def test_each_report_s_copy_is_its_own_or_its_document_s_and_the_log_is_read_once(tmp_path: Path, reads: Reads) -> None:
    stored(tmp_path)
    second = found_item(HELD_CALL, "reports", 2, "Another report", FETCHED.date()).identifier
    with reads(tmp_path) as counts:
        copy = read_from(tmp_path)
        found = [copy(report(POST)), copy(report(PDF)), copy(report(FOUND, HELD)), copy(report(second, HELD))]
    assert (found, counts["log"]) == (["wordpress", "pdf", "html", "html"], 1)


def test_the_read_count_counts_each_open_of_the_log_that_can_read_it_and_no_write_alone(
    tmp_path: Path, reads: Reads
) -> None:
    stored(tmp_path)
    log = tmp_path / LOG
    opens = [
        log.read_bytes,
        lambda: log.open("a+", encoding="utf-8").close(),
        lambda: os.close(os.open(log, os.O_RDONLY)),
        # An append as the store makes one, and a write through os.open: neither can read the log.
        lambda: log.open("a", encoding="utf-8").close(),
        lambda: os.close(os.open(log, os.O_WRONLY | os.O_APPEND)),
    ]
    counted: list[int] = []
    for each in opens:
        with reads(tmp_path) as counts:
            each()
        counted.append(counts["log"])
    assert counted == [1, 1, 1, 0, 0]


@pytest.mark.parametrize(
    ("content", "kept", "shown"), [(b"%PDF-1.7", "pdf", "PDF"), (b"Plain words", "html", "Web page")]
)
def test_a_report_a_project_links_is_read_from_its_download_and_one_not_a_known_file_is_a_web_page(
    tmp_path: Path, content: bytes, kept: str, shown: str
) -> None:
    # IATI's record of the report is kept beside its file, but its text is read from the file.
    [document, *_] = iati.reports(iati.activity(RECORD))
    store_linked(tmp_path, "hivos", Fetched(PDF, PDF, "A report", NO_RECORD), content, document, FETCHED)
    copy = read_from(tmp_path)(report(PDF))
    assert (copy, format_name(copy)) == (kept, shown)


def test_a_report_of_its_own_whose_address_ends_like_a_found_item_s_is_read_from_its_own_copy(tmp_path: Path) -> None:
    # Its address is the one a report found in the held call page would have.
    stored(tmp_path)
    store(tmp_path, "reports", "links", Fetched(FOUND, FOUND, FOUND, NO_RECORD), b"%PDF-1.7", FETCHED)
    assert read_from(tmp_path)(report(FOUND)) == "pdf"


def test_where_a_report_was_found_is_told_by_its_instructions_word_not_by_the_noun_its_link_shows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stored(tmp_path)
    monkeypatch.setitem(reports.SEARCHED, HELD, reports.SEARCHED[INSTRUCTIONS])
    assert read_from(tmp_path)(report(FOUND, HELD)) == "html"


def test_a_report_is_never_read_as_a_call_of_the_same_address_nor_a_found_one_as_a_saved_report(
    tmp_path: Path,
) -> None:
    stored(tmp_path)
    copy = read_from(tmp_path)
    with pytest.raises(ValueError, match=f"^no copy of {CALL} is saved$"):
        copy(report(CALL))
    found_in_post = found_item(
        Saved("wordpress", POST, "One", POST, FETCHED.date()), "reports", 1, "A report", FETCHED.date()
    )
    with pytest.raises(ValueError, match=f"^no copy of {POST} is saved$"):
        copy(report(found_in_post.identifier, HELD))


def test_a_call_s_card_row_at_a_report_s_address_is_never_taken_for_the_report_s_own(tmp_path: Path) -> None:
    stored(tmp_path)
    store(tmp_path, "reports", "links", Fetched(CALL, CALL, "A report", NO_RECORD), b"%PDF-1.7", FETCHED)
    # The call has its card and its row; the report's card was written and its row was not, as a stopped run leaves it.
    store_reading(tmp_path, HELD_CALL, FETCHED, "card written", "")
    assert read_from(tmp_path)(report(CALL)) == "pdf"


def test_a_found_report_whose_identifier_names_no_document_is_refused(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match=f"^{POST} names no document it was found in$"):
        read_from(tmp_path)(report(POST, HELD))


def test_a_report_saved_by_two_sources_shows_the_copy_of_the_source_its_card_was_written_from(tmp_path: Path) -> None:
    stored(tmp_path)
    store(tmp_path, "reports", "links", Fetched(POST, POST, "One", NO_RECORD), b"%PDF-1.7", FETCHED)
    store_reading(tmp_path, Saved("links", POST, "One", POST, FETCHED.date()), FETCHED, "card written", "")
    assert read_from(tmp_path)(report(POST)) == "pdf"


def test_a_document_saved_by_two_sources_as_two_kinds_of_copy_with_no_card_row_is_refused_naming_both(
    tmp_path: Path,
) -> None:
    stored(tmp_path)
    store(tmp_path, "reports", "links", Fetched(POST, POST, "One", NO_RECORD), b"%PDF-1.7", FETCHED)
    with pytest.raises(ValueError, match=f"^{POST} is saved as copies of more than one kind: pdf in links; wordpress"):
        read_from(tmp_path)(report(POST))
