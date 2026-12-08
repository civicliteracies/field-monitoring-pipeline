import xml.etree.ElementTree as ET
from pathlib import Path

import pytest
from pydantic import ValidationError

from field_monitoring_pipeline.data import iati
from field_monitoring_pipeline.data.fetch import NO_RECORD, Fetched
from field_monitoring_pipeline.data.models import Description, IatiProject, Organisation, Place, Topic
from field_monitoring_pipeline.data.record import FENCE, read_card, record_text
from field_monitoring_pipeline.data.store import (
    CardKey,
    Downloaded,
    Saved,
    already,
    carded,
    cards,
    code,
    item_key,
    saved,
    store,
    store_card,
    store_linked,
    store_project,
    stored,
)
from tests.samples import FETCHED, STAMP, log

RECORDED = Path(__file__).parent.parent / "replies" / "iati"
IDENTIFIER = "NL-KVK-41198677-00.0148"
RECORD = next(
    ET.tostring(each, encoding="unicode")
    for each in ET.parse(RECORDED / "stichting_hivos-recorded.xml").getroot().iter("iati-activity")
    if each.findtext("iati-identifier") == IDENTIFIER
)
PROJECT = Fetched(IDENTIFIER, iati.link(IDENTIFIER), "We Lead", NO_RECORD)
SAVED = Saved("hivos", IDENTIFIER, "We Lead", iati.link(IDENTIFIER), FETCHED.date())
REPORT = "https://hivos.org/assets/report.pdf"


def test_a_project_is_stored_as_its_record_in_its_source_s_folder_with_a_project_saved_row(tmp_path: Path) -> None:
    store_project(tmp_path, "hivos", PROJECT, RECORD, FETCHED)
    assert [path.name for path in (tmp_path / "raw" / "hivos").iterdir()] == [f"{code(IDENTIFIER)}.xml"]
    # The record's own bytes, its line feeds unchanged, so the copy is the same on every machine.
    assert (tmp_path / "raw" / "hivos" / f"{code(IDENTIFIER)}.xml").read_bytes() == RECORD.encode("utf-8")
    assert stored(tmp_path, "projects", SAVED) == RECORD
    assert saved(tmp_path, "projects") == [SAVED]
    assert log(tmp_path)[1] == [
        code(IDENTIFIER),
        "hivos",
        IDENTIFIER,
        "We Lead",
        iati.link(IDENTIFIER),
        STAMP,
        "project saved",
        "",
    ]


def test_a_linked_report_is_a_saved_report_with_iati_s_record_of_it_beside_its_file(tmp_path: Path) -> None:
    [document, *_] = iati.reports(iati.activity(RECORD))
    store_linked(tmp_path, "hivos", Fetched(REPORT, REPORT, "A report", NO_RECORD), b"%PDF-1.7\n", document, FETCHED)
    assert {path.name for path in (tmp_path / "raw" / "hivos").iterdir()} == {
        f"{code(REPORT)}.pdf",
        f"{code(REPORT)}.iati.json",
    }
    report = Saved("hivos", REPORT, "A report", REPORT, FETCHED.date())
    assert saved(tmp_path, "reports") == [report]
    assert stored(tmp_path, "reports", report) == Downloaded("pdf", b"%PDF-1.7\n", document)
    other = "https://data.org/reports/one.pdf"
    store(tmp_path, "reports", "links", Fetched(other, other, other, NO_RECORD), b"%PDF-1.7\n", FETCHED)
    assert stored(tmp_path, "reports", Saved("links", other, other, other, FETCHED.date())) == Downloaded(
        "pdf", b"%PDF-1.7\n", None
    )
    # A projects run never stores again a project or a report it already saved.
    store_project(tmp_path, "hivos", PROJECT, RECORD, FETCHED)
    assert already(tmp_path, "projects") == {("hivos", IDENTIFIER), ("hivos", REPORT), ("links", other)}


def made() -> IatiProject:
    record = iati.activity(RECORD)
    return IatiProject.model_validate({
        **record.model_dump(),
        "grade": "sure",
        "topics": (Topic(name="civic-space", mark="secondary"),),
        "link": iati.link(IDENTIFIER),
        "identifier": IDENTIFIER,
    })


def test_a_project_s_record_is_written_in_its_source_s_folder_found_by_its_key_and_read_back_the_same(
    tmp_path: Path,
) -> None:
    store_card(tmp_path, "projects", SAVED, item_key(SAVED), record_text(made()))
    [(path, text)] = cards(tmp_path, "projects")
    assert path.startswith("projects/hivos/")
    assert carded(tmp_path, "projects")(item_key(SAVED))
    assert not carded(tmp_path, "projects")(CardKey("another"))
    # The file is the project's record and nothing below it.
    assert text == record_text(made())
    assert text.endswith(f"\n{FENCE}\n")
    # Every fact is read back as written, the organisation with neither name nor reference included.
    assert read_card("projects", text) == made()


@pytest.mark.parametrize("text", ["", "  ", "None", "not stated"])
def test_a_stated_text_refuses_the_empty_text_none_and_not_stated_when_made_and_when_read_back(text: str) -> None:
    with pytest.raises(ValidationError, match="a stated text cannot be"):
        Description(line="", type=None, text=text)
    with pytest.raises(ValidationError, match="a stated text cannot be"):
        Organisation(line="", name=text, reference=None, roles=("funding",))
    with pytest.raises(ValidationError, match="a stated text cannot be"):
        Place(line="", kind="country", code="KE", name=text, percentage=None)
    organisation = Organisation.model_construct(line="", name=text, reference=None, roles=("funding",))
    written = made().model_copy(update={"organisations": (organisation,)})
    with pytest.raises(ValidationError, match="a stated text cannot be"):
        read_card("projects", record_text(written))


def test_a_stated_text_and_no_value_are_kept() -> None:
    assert Organisation(line="", name="Hivos", reference=None, roles=("funding",)).name == "Hivos"
    assert Place(line="", kind="country", code="KE", name=None, percentage=None).name is None
