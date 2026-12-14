"""What the funded projects tests share: IATI's files as the tests give them, and a projects run's stand-in.

The first part builds a project's record and reads the files IATI published on 29 November 2026, recorded beside
the tests. The second scripts a projects run: the funders' files, the reports they link, the model's answers, and the
documents already held when it starts.
"""

import datetime as dt
import json
import tomllib
from functools import cache
from pathlib import Path

import httpx2

from field_monitoring_pipeline.calls import SECTORS
from field_monitoring_pipeline.data import iati, projects, reports
from field_monitoring_pipeline.data.fetch import NO_RECORD, Fetched
from field_monitoring_pipeline.data.reading import ADDRESS
from field_monitoring_pipeline.data.settings import WatchList
from field_monitoring_pipeline.data.store import store
from tests.samples import (
    FETCHED,
    KEY,
    NONE,
    TOPIC_LIST,
    WATCH_LIST,
    Unscripted,
    binary,
    empty,
    judged_list,
    model_answer,
    opens_with,
    pdf,
    scripted,
)

RECORDED = Path(__file__).parent / "replies" / "iati"
# The funded projects' own copy of the topic list, so a word added to the list does not change these tests.
TOPICS = Path(__file__).parent / "data" / "judged" / "projects-topic-list.toml"
DAY = dt.date(2026, 11, 29)


def bulk(answers: dict[str, httpx2.Response]) -> httpx2.Client:
    # Each address is answered only as scripted; any other request is refused.
    def handler(request: httpx2.Request) -> httpx2.Response:
        if request.method != "GET" or str(request.url) not in answers:
            raise Unscripted(str(request.url))
        return answers[str(request.url)]

    return httpx2.Client(transport=httpx2.MockTransport(handler))


def project(
    identifier: str,
    *,
    ref: str = "XM-1",
    status: str = "2",
    title: str = "A grant",
    more: str = "",
    updated: str | None = None,
) -> str:
    stamp = "" if updated is None else f' last-updated-datetime="{updated}"'
    return (
        f'<iati-activity xml:lang="en"{stamp}><iati-identifier>{identifier}</iati-identifier>'
        f'<reporting-org ref="{ref}"/><title><narrative>{title}</narrative></title>'
        f'<activity-status code="{status}"/>{more}</iati-activity>'
    )


@cache
def recorded() -> dict[str, tuple[str, iati.FilesRead]]:
    # Each funder's answer over the recorded files, cut from the files IATI published on 29 November 2026, for the
    # copy of the funder entries kept beside them.
    with (RECORDED / "funders.toml").open("rb") as source:
        funders = WatchList.model_validate(tomllib.load(source)).funders()
    phrases = tuple(phrase.text for phrase in judged_list(TOPICS).phrases())
    names = {path.name: path.read_bytes() for path in RECORDED.glob("*.xml")}
    answers = {iati.FILES: httpx2.Response(200, content=(RECORDED / "files.json").read_bytes())}
    answers |= {
        f"https://bulk-data.iatistandard.org/{name.removesuffix('-recorded.xml')}/{name}": httpx2.Response(
            200, content=body
        )
        for name, body in names.items()
    }
    with bulk(answers) as client:
        files = iati.listed(client)
        return {
            source_id: (funder.publishers[0], iati.projects(funder, files, phrases, client, DAY))
            for source_id, funder in funders.items()
        }


BULK = "https://bulk-data.iatistandard.org/"
OWN_FILE, FAILING_FILE, OTHER_FILE = BULK + "pub/pub-1.xml", BULK + "pub/pub-2.xml", BULK + "other/other-1.xml"
FUNDERS = """
[source.example-funder]
name = "Example funder projects"
how = "iati-bulk"
references = ["XM-1"]
publishers = ["pub"]
codes = ["15153"]

[source.other-funder]
name = "Other funder projects"
how = "iati-bulk"
references = ["XM-2"]
publishers = ["other"]
codes = []
"""
# The one sector the projects name, as IATI's sector list gives it.
SECTOR_LIST = json.dumps({"data": [{"code": "15153", "name": "Media and free flow of information"}]})
KEPT, ASIDE, UNCHOSEN, THIRD = "XM-1-0001", "XM-1-0002", "XM-2-0001", "XM-1-0003"
# A Drive file is downloaded through its download address; its link stays the item's identifier and link.
RESULTS = "https://drive.google.com/file/d/results2025/view"
EVALUATION = "https://example.org/evaluation.pdf"
ASIDE_RESULTS = "https://example.org/roads-results.pdf"
THIRD_RESULTS = "https://example.org/councils-results.pdf"
BUDGETS = "Reporters trained in data journalism published the budgets of ten counties."
# The report a project links takes its title from IATI's record of it, and its title holds a phrase.
RESULTS_TITLE = "Data journalism results 2025"


def document(url: str, category: str, title: str) -> str:
    return (
        f'<document-link url="{url}"><title><narrative>{title}</narrative></title>'
        f'<category code="{category}"/></document-link>'
    )


def activities(*given: str) -> bytes:
    return f"<iati-activities>{''.join(given)}</iati-activities>".encode()


KEPT_PROJECT = (
    f'<iati-activity xml:lang="en"><iati-identifier>{KEPT}</iati-identifier>'
    '<reporting-org ref="XM-1"/><title><narrative>Data journalism for county budgets</narrative></title>'
    f'<description type="1"><narrative>{BUDGETS}</narrative></description><activity-status code="2"/>'
    '<activity-date type="2" iso-date="2025-01-15"/>'
    + document(RESULTS, "A08", RESULTS_TITLE)
    + document(EVALUATION, "A07", "Mid-term evaluation")
    # A country strategy the project links is not a report.
    + document("https://example.org/plan.pdf", "B03", "Country plan")
    + "</iati-activity>"
)
# Chosen by its sector code, and set aside by the topic check: it holds no phrase of the topic list.
ASIDE_PROJECT = (
    f'<iati-activity xml:lang="en"><iati-identifier>{ASIDE}</iati-identifier><reporting-org ref="XM-1"/>'
    '<title><narrative>Roads for the example country</narrative></title><activity-status code="2"/>'
    '<sector vocabulary="1" code="15153"/>' + document(ASIDE_RESULTS, "A08", "Roads results") + "</iati-activity>"
)
PROJECTS = activities(KEPT_PROJECT, ASIDE_PROJECT)
OTHER = activities(
    f'<iati-activity xml:lang="en"><iati-identifier>{UNCHOSEN}</iati-identifier>'
    '<reporting-org ref="XM-2"/><title><narrative>Rural water supply</narrative></title>'
    '<activity-status code="2"/></iati-activity>'
)
LISTED = json.dumps({
    "datasets": [
        {
            "short_name": name,
            "reporting_org_short_name": publisher,
            "last_known_good_dataset": {"cached_dataset_url_xml": url},
        }
        for name, publisher, url in (
            ("pub-1", "pub", OWN_FILE),
            ("pub-2", "pub", FAILING_FILE),
            ("pub-3", "pub", None),
            ("other-1", "other", OTHER_FILE),
        )
    ]
}).encode()
RESULTS_TEXT = "The project published the budgets of ten counties through data journalism."
# A projects run on these answers ends with two failures: the failing file and the evaluation's download.
ANSWERS = {
    iati.FILES: httpx2.Response(200, content=LISTED),
    OWN_FILE: httpx2.Response(200, content=PROJECTS),
    FAILING_FILE: httpx2.Response(500),
    OTHER_FILE: httpx2.Response(200, content=OTHER),
    iati.download(RESULTS): httpx2.Response(200, content=pdf(RESULTS_TEXT)),
    EVALUATION: httpx2.Response(404),
    THIRD_RESULTS: httpx2.Response(404),
}

CALL, SECOND_CALL, TRAINING, STRATEGY = (
    "https://eiti.org/call-for-proposals/grant",
    "https://eiti.org/call-for-proposals/second-grant",
    "https://example.org/training.pdf",
    "https://example.org/strategy.pdf",
)
GRANT = "With a grant from Example Trust, Open Data Kenya will publish county budgets through data journalism."
# The held call's page, which names a project.
PAGE = f"<html><body><p>{GRANT}</p></body></html>".encode()
TRAINED = "The Example Trust trained 40 reporters in data journalism."
PLANNED = "The Example Trust plans its work on data journalism from 2025 to 2029."
FOUND_TITLE = "Data journalism in Kenyan counties"
FOUND = (
    f'fieldbook --title "{FOUND_TITLE}" '
    f'--organisations "Example Trust (funder), Open Data Kenya (implementer)" --organisations-quote "{GRANT}" '
    "--places-not-stated --amount-not-stated --start-not-stated --end-not-stated"
)
FOUND_NOTES = empty("places", "amount", "start date", "end date")
OWN_REPORT = (
    'fieldbook --type "annual report" --organisation-not-stated --audience-not-stated --methodology-not-stated '
    "--results-not-stated --duration-not-stated --area-not-stated"
)


def answer(content: str) -> str:
    # The model's scripted answer, by the instructions the request opens with and the text it holds.
    if content.startswith("You read one report"):
        # The report a project links, and the report held from the start.
        scripted(content, RESULTS_TEXT, TRAINED)
        return OWN_REPORT
    if opens_with(content, projects.HELD):
        if GRANT in content:
            return FOUND
        # The held report and the held strategy name no project; any other text is one no test scripted.
        assert TRAINED in content or PLANNED in content
        return NONE
    # A reports run reads the held call for reports.
    assert opens_with(content, reports.HELD) and GRANT in content
    return NONE


def service(asked: list[str], fetched: list[str], answers: dict[str, httpx2.Response] = ANSWERS) -> httpx2.Client:
    def handler(request: httpx2.Request) -> httpx2.Response:
        url = str(request.url)
        if url == ADDRESS:
            assert request.method == "POST"
            assert request.headers["Authorization"] == f"Bearer {KEY}"
            asked.append(json.loads(request.read())["messages"][0]["content"])
            return model_answer(answer(asked[-1]))
        # The model's key goes to the model alone.
        assert "Authorization" not in request.headers
        if request.method != "GET" or url not in answers:
            raise Unscripted(url)
        fetched.append(url)
        return answers[url]

    return httpx2.Client(transport=httpx2.MockTransport(handler))


def written_lists(folder: Path) -> tuple[Path, Path]:
    # The run reads the sector list beside the topic list it is given.
    watch_list, topic_list = folder / "sources.toml", folder / "tags.toml"
    watch_list.write_text(WATCH_LIST + FUNDERS, encoding="utf-8")
    topic_list.write_text(TOPIC_LIST, encoding="utf-8")
    (folder / SECTORS).write_text(SECTOR_LIST, encoding="utf-8")
    return watch_list, topic_list


def held(folder: Path, *calls: str) -> Path:
    for link in calls:
        store(folder, "calls", "eiti", Fetched(link, link, "A call", NO_RECORD), PAGE, FETCHED)
    report = Fetched(TRAINING, TRAINING, "Data journalism training", NO_RECORD)
    store(folder, "reports", "field-files", report, pdf(TRAINED), FETCHED)
    return folder


def held_three(folder: Path) -> Path:
    # Three documents already held: a call's page that names a project, a report, and a strategy stored as a PDF
    # whose bytes are not UTF-8 text.
    held(folder, CALL)
    strategy = Fetched(STRATEGY, STRATEGY, "Example Trust strategy", NO_RECORD)
    store(folder, "strategies", "trust-strategy", strategy, binary(pdf(PLANNED)), FETCHED)
    return folder


HELD_ROWS = [
    (CALL, "first answer for projects", FOUND),
    (f"{CALL}#projects-1", "record written", FOUND_NOTES),
    (CALL, "read for projects", "1 found"),
    (TRAINING, "first answer for projects", NONE),
    (TRAINING, "read for projects", "0 found"),
    (STRATEGY, "first answer for projects", NONE),
    (STRATEGY, "read for projects", "0 found"),
]
