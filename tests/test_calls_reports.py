"""A reports run: its own reports, then each call already held, read once for the reports it names.

Recorded pages and scripted model answers only. The stand-in serves the reports' addresses it is given and the
model's address, and raises on any other, so a run that fetched a call source would fail. It answers the model's
address only for the key the tests hand to the run, and only for a text a test scripted.
"""

import datetime as dt
import json
import shutil
from collections.abc import Callable, Mapping
from pathlib import Path

import httpx2
import pytest

from field_monitoring_pipeline.calls import SITE as SITE_FOLDER
from field_monitoring_pipeline.calls import run
from field_monitoring_pipeline.data import extract, reports
from field_monitoring_pipeline.data.copies import found_at
from field_monitoring_pipeline.data.fetch import NO_RECORD, Fetched
from field_monitoring_pipeline.data.reading import ADDRESS
from field_monitoring_pipeline.data.record import read_card
from field_monitoring_pipeline.data.store import (
    PAGE,
    Saved,
    cards,
    earlier,
    found_item,
    item_key,
    saved,
    store,
    store_card,
    store_held_answer,
    store_reading,
)
from field_monitoring_pipeline.presentation.write import report_card
from tests.samples import (
    BOARD,
    EU,
    FETCHED,
    FOUND_ACCOUNTS,
    FOUND_NOTES,
    FOUND_STUDY,
    JOURNALISM,
    KEY,
    MISQUOTED,
    MISS_1,
    NO_LINE,
    NONE,
    NOTHING_READ,
    OFFER,
    TOPIC_LIST,
    VIEWS,
    WATCH_LIST,
    Unscripted,
    card_codes,
    found_record,
    kept,
    log,
    model_answer,
    opens_with,
    rows_from,
    rows_stored,
    scripted,
    stored,
)

SITE = "https://example.org/"
EXAMPLE, TRUST = VIEWS, "https://eiti.org/call-for-proposals/trust"
# The second call's link is not its identifier, so a report found in it shows which of the two it carries.
TRUST_LINK = "https://eiti.org/call-for-proposals/trust/overview"
EU_CALL = EU.identifier
JOURNALISM_PAGE, ROADS_PAGE = SITE + "reports/journalism", SITE + "reports/roads"
TRAINED = "The Example Trust trained 40 reporters in data journalism."
WORKED = "It worked in the example country for two years."
PUBLISHED = "The Example Trust published its evaluation of journalism training."
# A sentence of the recorded EU call's own text, which names no report.
NEWS = "Key data gaps affecting the news media sectors at European level are addressed"
PAGES = {
    JOURNALISM_PAGE: (
        f"<html><head><title>Data journalism training</title></head><body><p>{TRAINED}</p><p>{WORKED}</p></body></html>"
    ).encode(),
    ROADS_PAGE: b"<html><head><title>Roads</title></head><body><p>The Example Trust repaired roads.</p></body></html>",
}
REPORTS = f"""
[source.field-reports]
name = "Example reports"
url = "{SITE}reports"
how = "report-links"
kind = "reports"
links = [{{ url = "{JOURNALISM_PAGE}" }}, {{ url = "{ROADS_PAGE}" }}]
"""
# As the model answers: its reasoning first, then the one command line.
OWN_REPORT = (
    "In the proposal pass, the page names one organisation and one place.\n"
    f'fieldbook --type "research or case study" --organisation "The Example Trust" --organisation-quote "{TRAINED}" '
    "--audience-not-stated --methodology-not-stated --results-not-stated "
    f'--duration "two years" --duration-quote "{WORKED}" --area "the example country" --area-quote "{WORKED}"'
)
ONE = FOUND_STUDY.replace(
    "A study of journalism in the example country", "An evaluation of journalism training"
).replace(BOARD, PUBLISHED)
OWN_NOTES = [
    "who it was for: empty, because the model marked it not stated",
    "method: empty, because the model marked it not stated",
    "results: empty, because the model marked it not stated",
    "published: empty, because this source gives no date",
]
OWN_SET_ASIDE = "no phrase of the topic list in the title or labels; in the text, no two different phrases that are not weak within ten words of each other"
FOUND_SET_ASIDE = "no phrase of the topic list in the title; in the quoted sentences, no two different phrases that are not weak within ten words of each other"


def answer(content: str) -> str:
    # The model's scripted answer, by the instructions the request opens with and the text it holds.
    if content.startswith("You read one report"):
        scripted(content, TRAINED)
        return OWN_REPORT
    assert opens_with(content, reports.HELD)
    if "Example 2027 EITI Validation" in content:
        return f"{FOUND_STUDY}\n{FOUND_ACCOUNTS}"
    if PUBLISHED in content:
        return ONE
    # The EU call's record names no report; any other text is one no test scripted.
    assert NEWS in content
    return NONE


def service(
    asked: list[str],
    answers: Callable[[str], str] = answer,
    fetched: list[str] | None = None,
    pages: Mapping[str, bytes] = PAGES,
) -> httpx2.Client:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if str(request.url) != ADDRESS:
            # The model's key goes to the model alone.
            assert "Authorization" not in request.headers
            if request.method != "GET" or str(request.url) not in pages:
                raise Unscripted(str(request.url))
            if fetched is not None:
                fetched.append(str(request.url))
            return httpx2.Response(200, content=pages[str(request.url)])
        assert request.method == "POST"
        # The model service answers only the key the tests hand to the run.
        if request.headers["Authorization"] != f"Bearer {KEY}":
            return httpx2.Response(401)
        asked.append(json.loads(request.read())["messages"][0]["content"])
        return model_answer(answers(asked[-1]))

    return httpx2.Client(transport=httpx2.MockTransport(handler))


@pytest.fixture
def lists(tmp_path: Path) -> tuple[Path, Path]:
    # The calls' source beside a reports' source: a reports run asks only the second.
    watch_list, topic_list = tmp_path / "sources.toml", tmp_path / "tags.toml"
    watch_list.write_text(WATCH_LIST + REPORTS, encoding="utf-8")
    topic_list.write_text(TOPIC_LIST, encoding="utf-8")
    return watch_list, topic_list


# Three calls already held: an EITI page naming two reports, a page naming one, and an EU record naming none.
HELD_CALLS = (
    ("eiti", Fetched(EXAMPLE, EXAMPLE, "A call for views", NO_RECORD), OFFER),
    ("eiti", Fetched(TRUST, TRUST_LINK, "A second call", NO_RECORD), f"<html><p>{PUBLISHED}</p></html>".encode()),
    ("eu", Fetched(EU_CALL, SITE + "eu", "A grant", stored()), b"<html></html>"),
)


def held(folder: Path) -> Path:
    for source, call, page in HELD_CALLS:
        store(folder, "calls", source, call, page, FETCHED)
    return folder


@pytest.fixture
def data(tmp_path: Path) -> Path:
    return held(tmp_path / "data")


def own_card(item: Saved, topic_list: Path) -> str:
    # A report found in the held EITI call, its card made from the call's answer as a run makes it.
    reading = reports.prepare_held(extract.held_text(OFFER), ())
    return report_card(found_record(reading, f"{FOUND_STUDY}\n{FOUND_ACCOUNTS}", item, "reports", topic_list))


# The first row a reports run writes: the log's rows before it are its header and the calls stored for these tests.
FIRST_ROW = rows_stored(held)


def test_a_reports_run_reads_its_own_reports_and_each_held_call_once(
    data: Path, lists: tuple[Path, Path], tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    asked: list[str] = []
    found_notes = "; ".join(FOUND_NOTES)
    with service(asked) as client:
        assert run("reports", data, *lists, client, FETCHED, KEY) == 0
    assert rows_from(data, FIRST_ROW) == [
        (JOURNALISM_PAGE, "report saved", ""),
        (ROADS_PAGE, "report saved", ""),
        ("", "successful", "2 reports, 2 new, 0 failed"),
        # An own report is checked before its reading: the off-topic one costs no request.
        (JOURNALISM_PAGE, "first answer", OWN_REPORT),
        (JOURNALISM_PAGE, "card written", "; ".join(OWN_NOTES)),
        (ROADS_PAGE, "set aside", OWN_SET_ASIDE),
        # A held call's found reports are checked after its reading, each on its line's title and sentences.
        (EXAMPLE, "first answer for reports", f"{FOUND_STUDY}\n{FOUND_ACCOUNTS}"),
        (f"{EXAMPLE}#reports-1", "card written", found_notes),
        (f"{EXAMPLE}#reports-2", "set aside", FOUND_SET_ASIDE),
        (EXAMPLE, "read for reports", "2 found"),
        (TRUST, "first answer for reports", ONE),
        (f"{TRUST}#reports-1", "card written", found_notes),
        (TRUST, "read for reports", "1 found"),
        (EU_CALL, "first answer for reports", NONE),
        (EU_CALL, "read for reports", "0 found"),
    ]
    assert len(asked) == 4
    # The EU call is read from its record's text, which the model is sent whole.
    assert NEWS in asked[-1]
    assert capsys.readouterr().out == (
        "Example reports: 2 reports, 2 new, 0 failed\n"
        "Read: 2 reports, 1 card written, 1 set aside, 0 failed\n"
        "Held documents: 3 read, 2 cards written, 0 failed\n"
    )
    made = [read_card("reports", text) for _, text in cards(data, "reports")]
    # A found report carries its document's link, which is not always the document's identifier.
    assert sorted((report.identifier, report.link, report.instructions) for report in made) == [
        (f"{EXAMPLE}#reports-1", EXAMPLE, "reports-held-v1"),
        (f"{TRUST}#reports-1", TRUST_LINK, "reports-held-v1"),
        (JOURNALISM_PAGE, JOURNALISM_PAGE, "reports-v1"),
    ]
    assert all(JOURNALISM in report.topics for report in made)
    assert not (data / "calls").exists()
    assert not (data / "feed.xml").exists()
    # Run again: nothing is fetched, read or asked a second time; only the source's row is added.
    before, held = len(log(data)), kept(data)
    fetched: list[str] = []
    with service(asked, fetched=fetched) as client:
        assert run("reports", data, *lists, client, FETCHED, KEY) == 0
    assert rows_from(data, before) == [("", "nothing new", "2 reports, 0 new, 0 failed")]
    assert (len(asked), fetched) == (4, [])
    assert kept(data) == held
    # The cards go to a calls run with no call source and no call stored, which reads them back and publishes them.
    shown, watch_list = tmp_path / "shown", tmp_path / "reports only.toml"
    shutil.copytree(data / "reports", shown / "reports")
    watch_list.write_text(REPORTS, encoding="utf-8")
    with service([]) as client:
        assert run("calls", shown, watch_list, lists[1], client, FETCHED, KEY) == 0
    # No copy is stored beside the cards: each report is named in the log with the document its text was read from.
    found = (f"{EXAMPLE}#reports-1", f"{TRUST}#reports-1")
    read = {JOURNALISM_PAGE: JOURNALISM_PAGE} | {report: found_at(report, "reports")[0] for report in found}
    assert set(rows_from(shown, 1)) == {
        (report, "no format stated", f"not stated: a format; no copy of {document} is saved")
        for report, document in read.items()
    }
    page = (tmp_path / SITE_FOLDER / PAGE).read_text(encoding="utf-8")
    # The two held reports open the document they were found in; the own report opens itself.
    assert (page.count("Open the document it was found in"), page.count("Open the report")) == (2, 1)


def test_a_reports_run_hands_the_model_the_key_it_was_given(data: Path, lists: tuple[Path, Path]) -> None:
    asked: list[str] = []
    with service(asked) as client:
        # The own report with a topic and the three held calls each fail; nothing is answered.
        assert run("reports", data, *lists, client, FETCHED, "another key") == 4
    assert asked == []
    assert [row[1] for row in rows_from(data, FIRST_ROW) if row[0] in (JOURNALISM_PAGE, EU_CALL)][-2:] == [
        "failed",
        "failed for reports",
    ]


def test_a_reply_with_no_text_twice_fails_a_report_s_reading_and_the_reports_run_goes_on(
    data: Path, lists: tuple[Path, Path]
) -> None:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if str(request.url) != ADDRESS:
            return httpx2.Response(200, content=PAGES[str(request.url)])
        return httpx2.Response(200, json={"choices": [{"message": {"content": None}}]})

    # A reply with no text is an empty answer: asked once more, then the failed row, and the run goes on.
    with httpx2.Client(transport=httpx2.MockTransport(handler)) as client:
        # The own report's reading and the three held documents' readings fail.
        assert run("reports", data, *lists, client, FETCHED, KEY) == 4
    own = [row for row in rows_from(data, FIRST_ROW) if row[0] == JOURNALISM_PAGE]
    assert own[-3:-1] == [
        (JOURNALISM_PAGE, "no text", "the reply's message held no text"),
        (JOURNALISM_PAGE, "second answer", ""),
    ]
    assert own[-1][1] == "failed"
    assert own[-1][2].startswith("ValueError: first answer: ")


def test_a_held_reading_that_stopped_takes_its_items_from_the_answers_the_log_keeps(
    data: Path, lists: tuple[Path, Path]
) -> None:
    document = saved(data, "calls")[0]
    assert document.identifier == EXAMPLE
    store_held_answer(data, "reports", document, FETCHED, "first answer", f"{FOUND_STUDY}\n{FOUND_ACCOUNTS}")
    # The run stopped after the first item's card, before its row: the card is that item's own.
    first = found_item(document, "reports", 1, "A study of journalism in the example country", FETCHED.date())
    card = own_card(first, lists[1])
    store_card(data, "reports", first, item_key(first), card)
    before = len(log(data))
    asked: list[str] = []
    # A week later, so a second card for the first item would carry another day in its file's name.
    with service(asked) as client:
        assert run("reports", data, *lists, client, FETCHED + dt.timedelta(weeks=1), KEY) == 0
    assert not any("Example 2027 EITI Validation" in content for content in asked)
    assert [row for row in rows_from(data, before) if row[0].startswith(EXAMPLE)] == [
        (f"{EXAMPLE}#reports-1", "card written", "; ".join(FOUND_NOTES)),
        (f"{EXAMPLE}#reports-2", "set aside", FOUND_SET_ASIDE),
        (EXAMPLE, "read for reports", "2 found"),
    ]
    # The first item keeps its one card, as it was: with the other call's and the own report's, three in all.
    assert len(cards(data, "reports")) == 3
    assert card in [text for _, text in cards(data, "reports")]
    codes = card_codes(data, "reports")
    assert len(set(codes)) == len(codes)


def test_a_found_report_with_its_card_and_its_row_gets_nothing_more_after_a_stop(
    data: Path, lists: tuple[Path, Path]
) -> None:
    document = saved(data, "calls")[0]
    assert document.identifier == EXAMPLE
    store_held_answer(data, "reports", document, FETCHED, "first answer", f"{FOUND_STUDY}\n{FOUND_ACCOUNTS}")
    # The run stopped after the first item's card and row, before its document's row.
    first = found_item(document, "reports", 1, "A study of journalism in the example country", FETCHED.date())
    store_card(data, "reports", first, item_key(first), own_card(first, lists[1]))
    store_reading(data, first, FETCHED, "card written", "")
    before = len(log(data))
    with service([]) as client:
        assert run("reports", data, *lists, client, FETCHED, KEY) == 0
    assert [row[:2] for row in rows_from(data, before) if row[0].startswith(EXAMPLE)] == [
        (f"{EXAMPLE}#reports-2", "set aside"),
        (EXAMPLE, "read for reports"),
    ]
    assert len(cards(data, "reports")) == 3


def test_an_item_already_given_its_row_gets_nothing_more(data: Path, lists: tuple[Path, Path]) -> None:
    document = saved(data, "calls")[0]
    store_held_answer(data, "reports", document, FETCHED, "first answer", f"{FOUND_STUDY}\n{FOUND_ACCOUNTS}")
    second = found_item(document, "reports", 2, "Annual accounts", FETCHED.date())
    store_reading(data, second, FETCHED, "set aside", FOUND_SET_ASIDE)
    before = len(log(data))
    with service([]) as client:
        assert run("reports", data, *lists, client, FETCHED, KEY) == 0
    assert [row[:2] for row in rows_from(data, before) if row[0].startswith(EXAMPLE)] == [
        (f"{EXAMPLE}#reports-1", "card written"),
        (EXAMPLE, "read for reports"),
    ]


def test_a_held_reading_that_fails_has_its_failed_row_and_is_read_afresh_next_run(
    data: Path, lists: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    def unusable(content: str) -> str:
        return NO_LINE if "Example 2027 EITI Validation" in content else answer(content)

    asked: list[str] = []
    with service(asked, unusable) as client:
        assert run("reports", data, *lists, client, FETCHED, KEY) == 1
    # The failed document is counted as failed, not as read.
    assert "Held documents: 2 read, 1 card written, 1 failed\n" in capsys.readouterr().out
    document = Saved("eiti", EXAMPLE, "A call for views", EXAMPLE, FETCHED.date())
    assert [row[1:] for row in rows_from(data, FIRST_ROW) if row[0] == EXAMPLE] == [
        ("first answer for reports", NO_LINE),
        ("second answer for reports", NO_LINE),
        ("failed for reports", f"ValueError: first answer: {NOTHING_READ}; second answer: {NOTHING_READ}"),
    ]
    # A failed reading leaves no earlier answer; a stopped one leaves those after the last failed row.
    assert earlier(data, "reports").get((document.source, document.identifier), ()) == ()
    store_held_answer(data, "reports", document, FETCHED, "first answer", MISQUOTED)
    with service(asked) as client:
        assert run("reports", data, *lists, client, FETCHED, KEY) == 0
    assert [row for row in rows_from(data, FIRST_ROW) if row[0].startswith(EXAMPLE)][-4:] == [
        (EXAMPLE, "second answer for reports", f"{FOUND_STUDY}\n{FOUND_ACCOUNTS}"),
        (f"{EXAMPLE}#reports-1", "card written", "; ".join(FOUND_NOTES)),
        (f"{EXAMPLE}#reports-2", "set aside", FOUND_SET_ASIDE),
        (EXAMPLE, "read for reports", f"2 found; first answer: {MISS_1}"),
    ]


def test_a_held_page_with_two_dates_is_still_read_for_reports(tmp_path: Path, lists: tuple[Path, Path]) -> None:
    # Two closing dates fail a call's own reading; for a later kind the page is only its words.
    folder = tmp_path / "data"
    times = '<time datetime="2027-01-01">1 January</time><time datetime="2027-02-01">1 February</time>'
    page = f"<html><body>{times}<p>{PUBLISHED}</p></body></html>".encode()
    store(folder, "calls", "eiti", Fetched(TRUST, TRUST, "A call with two dates", NO_RECORD), page, FETCHED)
    with service([]) as client:
        assert run("reports", folder, *lists, client, FETCHED, KEY) == 0
    assert [row[:2] for row in rows_from(folder, 1) if row[0].startswith(TRUST)][-2:] == [
        (f"{TRUST}#reports-1", "card written"),
        (TRUST, "read for reports"),
    ]
