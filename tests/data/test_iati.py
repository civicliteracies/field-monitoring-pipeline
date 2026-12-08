import datetime as dt
import json
import weakref
import xml.etree.ElementTree as ET

import httpx2
import pytest

from field_monitoring_pipeline.data import iati
from field_monitoring_pipeline.data.settings import IatiFunder
from tests.samples import Unscripted
from tests.samples_projects import (
    DAY,
    RECORDED,
    bulk,
    project,
    recorded,
)

FUNDER = IatiFunder(name="A funder", how="iati-bulk", references=("XM-1",), publishers=("pub",), codes=("15153",))
PHRASES = ("open data",)


def address(name: str) -> str:
    return f"https://bulk-data.iatistandard.org/pub/{name}.xml"


def listing(*files: tuple[str, str, str | None]) -> httpx2.Response:
    datasets = [
        {
            "short_name": name,
            "reporting_org_short_name": publisher,
            "last_known_good_dataset": {"cached_dataset_url_xml": url},
        }
        for name, publisher, url in files
    ]
    return httpx2.Response(200, content=json.dumps({"datasets": datasets}).encode())


def file(*projects: str) -> httpx2.Response:
    return httpx2.Response(200, content=f"<iati-activities>{''.join(projects)}</iati-activities>".encode())


def kept(answers: dict[str, httpx2.Response], funder: IatiFunder = FUNDER, day: dt.date = DAY) -> iati.FilesRead:
    with bulk(answers) as client:
        return iati.projects(funder, iati.listed(client), PHRASES, client, day)


def dated(kind: str, day: str) -> str:
    return f'<activity-date type="{kind}" iso-date="{day}"/>'


def test_a_project_is_taken_by_its_funder_its_status_its_end_and_a_phrase_or_a_code() -> None:
    held = file(
        project("by-title", title="An open data portal"),
        project("by-description", more="<description><narrative>Open-Data for cities</narrative></description>"),
        project("by-sector-label", more='<sector vocabulary="99" code="1"><narrative>open data</narrative></sector>'),
        project("by-code", more='<sector code="15153"/>'),
        project("by-code-in-its-list", more='<sector vocabulary="1" code="15153"/>'),
        # The funder's code counts only in the five-digit sector code list.
        project("by-code-in-another-list", more='<sector vocabulary="2" code="15153"/>'),
        project("by-nothing"),
        project("another-funder", ref="XM-2", title="An open data portal"),
        project("in-pipeline", status="1", title="An open data portal"),
        project("cancelled", status="5", title="An open data portal"),
        project("finalising", status="3", title="An open data portal"),
        # The end is 24 months before the day at the earliest, whatever the status: the actual end, else the planned.
        project("closed-on-the-border", status="4", title="Open data", more=dated("4", "2024-11-29")),
        project("closed-before-it", status="4", title="Open data", more=dated("4", "2024-11-28")),
        project("running-ended-before-it", title="Open data", more=dated("4", "2024-11-28")),
        project("closed-planned", status="4", title="Open data", more=dated("3", "2025-01-01")),
        project("closed-empty-actual", status="4", title="Open data", more=dated("4", "") + dated("3", "2025-01-01")),
        project(
            "closed-actual-first",
            status="4",
            title="Open data",
            more=dated("3", "2026-01-01") + dated("4", "2024-01-01"),
        ),
        # A project with no end is taken, closed or not: the run places it by its start.
        project("running-no-end", title="Open data"),
        project("closed-no-end", status="4", title="Open data"),
        # An end that cannot be read keeps the project: its record's reading fails it.
        project("closed-end-unreadable", status="4", title="Open data", more=dated("4", "29-11-2025")),
    )
    found = kept({iati.FILES: listing(("pub-a", "pub", address("pub-a"))), address("pub-a"): held})
    assert [each.identifier for each in found.projects] == [
        "by-title",
        "by-description",
        "by-sector-label",
        "by-code",
        "by-code-in-its-list",
        "finalising",
        "closed-on-the-border",
        "closed-planned",
        "closed-empty-actual",
        "running-no-end",
        "closed-no-end",
        "closed-end-unreadable",
    ]
    assert found.projects[0].title == "An open data portal"
    assert found.projects[0].record.startswith('<iati-activity xml:lang="en"><iati-identifier>by-title<')
    assert (found.failed, found.no_copy) == ((), ())
    with pytest.raises(ValueError, match="29-11-2025"):
        iati.activity(found.projects[-1].record)


@pytest.mark.parametrize(("end", "taken"), [("2026-02-28", []), ("2026-03-01", ["x"])])
def test_a_run_on_29_february_counts_from_the_1st_of_march_two_years_before(end: str, taken: list[str]) -> None:
    given = file(project("x", status="4", title="Open data", more=dated("4", end)))
    found = kept(
        {iati.FILES: listing(("pub-a", "pub", address("pub-a"))), address("pub-a"): given}, day=dt.date(2028, 2, 29)
    )
    assert [each.identifier for each in found.projects] == taken


OLD_START = "not stated: an end date; its start, {}, is more than 24 months before the run's day"


@pytest.mark.parametrize(
    ("status", "dates", "reason"),
    [
        # An end, actual or planned, places the project, by the rule that took it.
        ("2", dated("4", "2025-01-01"), None),
        ("2", dated("3", "2025-01-01"), None),
        # With no end, the actual start places it, else the planned start, at 24 months before the day and not a day
        # more, whatever its status.
        ("2", dated("2", "2024-11-29"), None),
        ("4", dated("1", "2025-08-01"), None),
        ("2", dated("2", "2024-11-28"), OLD_START.format("2024-11-28")),
        ("2", dated("2", "2017-12-01") + dated("1", "2025-08-01"), OLD_START.format("2017-12-01")),
        ("4", dated("1", "2019-08-25"), OLD_START.format("2019-08-25")),
        # An empty start is none.
        ("2", dated("2", "") + dated("1", "2017-12-01"), OLD_START.format("2017-12-01")),
        ("4", "", "not stated: an end date; not stated: a start date"),
        ("2", dated("2", ""), "not stated: an end date; not stated: a start date"),
    ],
)
def test_a_project_that_gives_no_end_is_placed_by_its_start_or_given_its_reason(
    status: str, dates: str, reason: str | None
) -> None:
    record = iati.activity(project("x", status=status, title="Open data", more=dates))
    assert iati.undated(record, DAY) == reason


def test_only_the_funder_s_files_are_read_in_the_order_of_their_names_and_the_copy_updated_last_decides() -> None:
    # The other publisher's file and the file with no copy are never asked: the double refuses any request.
    files = listing(
        ("pub-b", "pub", address("pub-b")),
        ("other-a", "other", address("other-a")),
        ("pub-c", "pub", None),
        ("pub-a", "pub", address("pub-a")),
    )
    older, newer = "2021-02-10T01:01:01", "2026-02-25T01:01:01"
    found = kept({
        iati.FILES: files,
        address("pub-a"): file(
            project("newer-in-a-later-file", title="Open data, older", updated=older),
            project("older-in-a-later-file", title="Open data, newer", updated=newer),
            project("held-back", title="Open data", updated=older),
            project("updated-at-once", title="Open data, first"),
        ),
        address("pub-b"): file(
            project("newer-in-a-later-file", title="Open data, newer", updated=newer),
            project("older-in-a-later-file", title="Open data, older", updated=older),
            project("held-back", status="1", updated=newer),
            project("updated-at-once", title="Open data, second"),
        ),
    })
    # A newer copy left out leaves out the older one too; of two copies updated at once, the first decides.
    assert [(each.identifier, each.title) for each in found.projects] == [
        ("newer-in-a-later-file", "Open data, newer"),
        ("older-in-a-later-file", "Open data, newer"),
        ("updated-at-once", "Open data, first"),
    ]
    assert found.no_copy == ("pub-c",)


def test_no_file_s_tree_is_held_when_the_next_file_is_asked_for(monkeypatch: pytest.MonkeyPatch) -> None:
    trees: list[weakref.ref[ET.Element]] = []
    parse = ET.fromstring

    def parsed(text: bytes) -> ET.Element:
        root = parse(text)
        trees.append(weakref.ref(root))
        return root

    monkeypatch.setattr(iati.ET, "fromstring", parsed)
    names = ("pub-a", "pub-b", "pub-c")
    answers = {address(name): file(project(name, title="Open data")) for name in names}

    def handler(request: httpx2.Request) -> httpx2.Response:
        if str(request.url) == iati.FILES:
            return listing(*((name, "pub", address(name)) for name in names))
        assert all(tree() is None for tree in trees)
        return answers[str(request.url)]

    with httpx2.Client(transport=httpx2.MockTransport(handler)) as client:
        found = iati.projects(FUNDER, iati.listed(client), PHRASES, client, DAY)
    assert [each.identifier for each in found.projects] == list(names)
    assert len(trees) == 3


def test_a_carriage_return_in_a_text_reads_back_from_the_stored_copy_as_the_file_gives_it() -> None:
    given = "<description><narrative>Open data&#13;\nfor cities</narrative></description>"
    found = kept({
        iati.FILES: listing(("pub-a", "pub", address("pub-a"))),
        address("pub-a"): file(project("x", more=given)),
    })
    [each] = found.projects
    assert [description.text for description in iati.activity(each.record).descriptions] == ["Open data\r\nfor cities"]


def test_a_file_that_fails_is_kept_with_its_error_and_the_other_files_are_read() -> None:
    unaskable = "https://bulk-data.iatistandard.org:port/pub/pub-d.xml"
    files = listing(
        *((name, "pub", address(name)) for name in ("pub-a", "pub-b", "pub-c")), ("pub-d", "pub", unaskable)
    )
    found = kept({
        iati.FILES: files,
        address("pub-a"): httpx2.Response(404),
        address("pub-b"): httpx2.Response(200, content=b"not a file of projects"),
        address("pub-c"): file(project("read", title="Open data")),
    })
    assert [each.identifier for each in found.projects] == ["read"]
    assert [where for where, _ in found.failed] == [address("pub-a"), address("pub-b"), unaskable]
    assert [type(error) for _, error in found.failed] == [httpx2.HTTPStatusError, ET.ParseError, httpx2.InvalidURL]


def test_a_short_name_iati_lists_no_file_under_fails_and_the_funder_s_other_files_are_read() -> None:
    funder = FUNDER.model_copy(update={"publishers": ("pub", "gone")})
    found = kept(
        {
            iati.FILES: listing(("pub-a", "pub", address("pub-a"))),
            address("pub-a"): file(project("x", title="Open data")),
        },
        funder,
    )
    assert [(where, str(error)) for where, error in found.failed] == [("gone", "IATI lists no file under this name")]
    assert [each.identifier for each in found.projects] == ["x"]


def test_iati_s_files_are_read_only_with_an_xml_engine_that_refuses_outside_entities(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(iati.expat, "version_info", (2, 7, 1))
    # The double refuses every request: the version is checked before any.
    with bulk({}) as client, pytest.raises(ValueError, match=r"2\.7\.1"):
        iati.listed(client)


def test_a_request_the_double_was_not_given_is_refused_and_not_taken_for_a_failed_file() -> None:
    with pytest.raises(Unscripted, match="pub-a"):
        kept({iati.FILES: listing(("pub-a", "pub", address("pub-a")))})


@pytest.mark.parametrize(
    ("identifier", "page"),
    [
        pytest.param("NL-KVK-41198677-00.0148 - Kenya", "NL-KVK-41198677-00.0148%20-%20Kenya", id="spaces"),
        pytest.param("US-EIN-22-3087809-Esma'niQ5", "US-EIN-22-3087809-Esma%27niQ5", id="an apostrophe"),
        pytest.param("XM-DAC-301-2-110327-001", "XM-DAC-301-2-110327-001", id="plain"),
    ],
)
def test_a_project_s_link_gives_its_identifier_encoded(identifier: str, page: str) -> None:
    assert iati.link(identifier) == iati.PAGE + page


@pytest.mark.parametrize(
    "source_id",
    ["gates-foundation", "idrc", "hewlett-foundation", "luminate", "hivos", "irex", "transparency-international"],
)
def test_each_funder_takes_every_project_of_its_recorded_file_and_each_record_reads(source_id: str) -> None:
    publisher, found = recorded()[source_id]
    root = ET.parse(RECORDED / f"{publisher}-recorded.xml").getroot()
    assert [each.identifier for each in found.projects] == [
        (each.findtext("iati-identifier") or "") for each in root.iter("iati-activity")
    ]
    assert found.failed == ()
    for each in found.projects:
        iati.activity(each.record)
