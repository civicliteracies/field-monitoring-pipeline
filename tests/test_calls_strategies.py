"""A strategies run: its own strategies, then each call and each report already held, read once for the strategies
it names.

Scripted pages and model answers only. The stand-in serves the two strategies' addresses and the model's
address, and raises on any other, so a run that fetched a call source or a report source would fail.
"""

import datetime as dt
import json
from pathlib import Path
from typing import Literal

import httpx2
import pytest

from field_monitoring_pipeline.calls import run
from field_monitoring_pipeline.data import extract, strategies
from field_monitoring_pipeline.data.fetch import NO_RECORD, Fetched
from field_monitoring_pipeline.data.models import Topic
from field_monitoring_pipeline.data.reading import ADDRESS
from field_monitoring_pipeline.data.record import read_card, record_text
from field_monitoring_pipeline.data.store import (
    cards,
    found_item,
    item_key,
    saved,
    store,
    store_card,
    store_held,
    store_held_answer,
)
from tests.samples import (
    FETCHED,
    KEY,
    NONE,
    TOPIC_LIST,
    WATCH_LIST,
    Unscripted,
    binary,
    card_codes,
    empty,
    found_record,
    kept,
    log,
    model_answer,
    opens_with,
    pdf,
    rows_from,
    rows_stored,
    scripted,
)

SITE = "https://example.org/"
TRUST, FRAMEWORK = SITE + "trust-strategy.pdf", SITE + "framework.pdf"
CALL, TRAINING = "https://eiti.org/call-for-proposals/plan", SITE + "files/training.pdf"
TITLE = "Example Trust Strategy 2025-2029"
IS = "The Example Trust is a private foundation."
YEARS = "This strategy guides our work from 2025 to 2029."
PRESS = "It funds data journalism and investigative journalism in the example country."
LEARN = "Funders learn together about participatory governance."
TRAINED = "The Example Trust trained 40 reporters in data journalism."
STRATEGIES = f"""
[source.trust-strategy]
name = "Example Trust strategy"
url = "{TRUST}"
how = "report-links"
kind = "strategies"
links = [{{ url = "{TRUST}", title = "{TITLE}" }}]

[source.framework]
name = "Example framework"
url = "{FRAMEWORK}"
how = "report-links"
kind = "strategies"
topics = ["governance"]
links = [{{ url = "{FRAMEWORK}", title = "Example Framework 2025-2029" }}]
"""
PAGES = {
    # The design program's leftover title inside the file is not the strategy's title.
    TRUST: pdf(IS, YEARS, PRESS, title="Layout 1"),
    FRAMEWORK: pdf(LEARN),
}
REST = (
    "--aims-not-stated --area-not-stated --audience-not-stated --approach-not-stated "
    "--partners-not-stated --changes-not-stated"
)
PERIOD = f'--period-start "2025" --period-end "2029" --period-quote "{YEARS}"'
OWN = (
    f'fieldbook --type "institutional" --organisation "Example Trust" --organisation-quote "{IS}" {PERIOD} '
    f'--work "data journalism" --work-quote "{PRESS}" {REST}'
)
BARE = f'fieldbook --type "institutional" --organisation-not-stated --period-not-stated --work-not-stated {REST}'
FOUND = (
    f'fieldbook --title "A strategy for democracy" --type "thematic" --organisation "Example Trust" '
    f'--organisation-quote "{IS}" {PERIOD} --work-not-stated {REST}'
)
# The held call's page, which names a strategy.
PAGE = f"<html><body><p>The trust announced a plan.</p><p>{IS}</p><p>{YEARS}</p></body></html>".encode()
JOURNALISM = Topic(name="data-journalism", mark="secondary")
GOVERNANCE = Topic(name="governance", mark="secondary")
CIVIC_SPACE = Topic(name="civic-space", mark="secondary")


def answer(content: str) -> str:
    # The model's scripted answer, by the instructions the request opens with and the text it holds.
    if content.startswith("You read one strategy"):
        scripted(content, PRESS, LEARN)
        return OWN if PRESS in content else BARE
    assert opens_with(content, strategies.HELD)
    if "The trust announced a plan." in content:
        return FOUND
    # The held report names no strategy; any other text is one no test scripted.
    assert f"Title: Data journalism training\n{TRAINED}" in content
    return NONE


def service(asked: list[str], fetched: list[str]) -> httpx2.Client:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if str(request.url) != ADDRESS:
            # The model's key goes to the model alone.
            assert "Authorization" not in request.headers
            if request.method != "GET" or str(request.url) not in PAGES:
                raise Unscripted(str(request.url))
            fetched.append(str(request.url))
            return httpx2.Response(200, content=PAGES[str(request.url)])
        assert request.method == "POST"
        assert request.headers["Authorization"] == f"Bearer {KEY}"
        asked.append(json.loads(request.read())["messages"][0]["content"])
        return model_answer(answer(asked[-1]))

    return httpx2.Client(transport=httpx2.MockTransport(handler))


@pytest.fixture
def lists(tmp_path: Path) -> tuple[Path, Path]:
    watch_list, topic_list = tmp_path / "sources.toml", tmp_path / "tags.toml"
    watch_list.write_text(WATCH_LIST + STRATEGIES, encoding="utf-8")
    topic_list.write_text(TOPIC_LIST, encoding="utf-8")
    return watch_list, topic_list


def held(folder: Path) -> Path:
    # Two documents already held: a call's page that names a strategy, and a report stored as a PDF.
    store(folder, "calls", "eiti", Fetched(CALL, CALL, "A call", NO_RECORD), PAGE, FETCHED)
    report = Fetched(TRAINING, TRAINING, "Data journalism training", NO_RECORD)
    store(folder, "reports", "field-files", report, binary(pdf(TRAINED)), FETCHED)
    return folder


@pytest.fixture
def data(tmp_path: Path) -> Path:
    return held(tmp_path / "data")


WORK = "what it will work on"
LAST = ("where", "for whom", "how", "with whom", "what changed since the last one")


# The first row a strategies run writes: the log's rows before it are its header and the documents stored for these tests.
FIRST_ROW = rows_stored(held)


def test_a_strategies_run_reads_its_own_strategies_and_each_held_call_and_report_once(
    data: Path, lists: tuple[Path, Path], capsys: pytest.CaptureFixture[str]
) -> None:
    asked: list[str] = []
    fetched: list[str] = []
    # The held report's bytes are not UTF-8 text, so the calls' reader of a held page could not read it.
    with pytest.raises(UnicodeDecodeError):
        binary(pdf(TRAINED)).decode("utf-8")
    with service(asked, fetched) as client:
        assert run("strategies", data, *lists, client, FETCHED, KEY) == 0
    assert fetched == [TRUST, FRAMEWORK]
    assert rows_from(data, FIRST_ROW) == [
        (TRUST, "strategy saved", ""),
        ("", "successful", "1 strategy, 1 new, 0 failed"),
        (FRAMEWORK, "strategy saved", ""),
        ("", "successful", "1 strategy, 1 new, 0 failed"),
        (FRAMEWORK, "first answer", BARE),
        (FRAMEWORK, "record written", empty("organisation", "period", "what it aims to achieve", WORK, *LAST)),
        (TRUST, "first answer", OWN),
        (TRUST, "record written", empty("what it aims to achieve", *LAST)),
        # The held call, then the held report, each read once for strategies.
        (CALL, "first answer for strategies", FOUND),
        (f"{CALL}#strategies-1", "record written", empty("what it aims to achieve", WORK, *LAST)),
        (CALL, "read for strategies", "1 found"),
        (TRAINING, "first answer for strategies", NONE),
        (TRAINING, "read for strategies", "0 found"),
    ]
    assert len(asked) == 4
    assert capsys.readouterr().out == (
        "Example Trust strategy: 1 strategy, 1 new, 0 failed\n"
        "Example framework: 1 strategy, 1 new, 0 failed\n"
        "Read: 2 strategies, 2 records written, 0 set aside, 0 failed\n"
        "Held documents: 2 read, 1 record written, 0 failed\n"
    )
    read = [read_card("strategies", text) for _, text in cards(data, "strategies")]
    # Each file the run wrote is its strategy's record and nothing below it.
    assert [text for _, text in cards(data, "strategies")] == [record_text(strategy) for strategy in read]
    made = {strategy.identifier: strategy for strategy in read}
    assert {identifier: (each.title, each.instructions, each.topics) for identifier, each in made.items()} == {
        # The title is the one written on the watch list, and the topic comes from the strategy's own text.
        TRUST: (TITLE, "strategies-v1", (JOURNALISM,)),
        # Its text holds no phrase of the topic list: its topic is the one its source names.
        FRAMEWORK: ("Example Framework 2025-2029", "strategies-v1", (GOVERNANCE,)),
        f"{CALL}#strategies-1": ("A strategy for democracy", "strategies-held-v1", (CIVIC_SPACE,)),
    }
    period = made[TRUST].period
    assert period is not None
    assert (period.start, period.end, period.found) == (2025, 2029, True)
    assert not (data / "feed.xml").exists()
    assert not (data / "reports").exists()
    # Run again: nothing is fetched, read or asked a second time; only each source's row is added.
    before = len(log(data))
    held = kept(data)
    fetched.clear()
    with service(asked, fetched) as client:
        assert run("strategies", data, *lists, client, FETCHED, KEY) == 0
    assert rows_from(data, before) == [
        ("", "nothing new", "1 strategy, 0 new, 0 failed"),
        ("", "nothing new", "1 strategy, 0 new, 0 failed"),
    ]
    assert (len(asked), fetched) == (4, [])
    assert kept(data) == held


def test_a_found_strategy_whose_file_was_written_before_its_row_gets_that_row_and_no_second_file_after_a_stop(
    data: Path, lists: tuple[Path, Path]
) -> None:
    document = saved(data, "calls")[0]
    assert document.identifier == CALL
    store_held_answer(data, "strategies", document, FETCHED, "first answer", FOUND)
    # The run stopped after the found strategy's file, before its row: the file is its own record.
    first = found_item(document, "strategies", 1, "A strategy for democracy", FETCHED.date())
    record = record_text(
        found_record(strategies.prepare_held(extract.held_text(PAGE), ()), FOUND, first, "strategies", lists[1])
    )
    store_card(data, "strategies", first, item_key(first), record)
    before = len(log(data))
    asked: list[str] = []
    # A week later, so a second file for the found strategy would carry another day in its name.
    with service(asked, []) as client:
        assert run("strategies", data, *lists, client, FETCHED + dt.timedelta(weeks=1), KEY) == 0
    assert not any("The trust announced a plan." in content for content in asked)
    assert [row[:2] for row in rows_from(data, before) if row[0].startswith(CALL)] == [
        (first.identifier, "record written"),
        (CALL, "read for strategies"),
    ]
    # The found strategy keeps its one file, as it was: with the two own strategies', three in all.
    assert len(cards(data, "strategies")) == 3
    assert record in [text for _, text in cards(data, "strategies")]
    codes = card_codes(data, "strategies")
    assert len(set(codes)) == len(codes)


@pytest.mark.parametrize(
    ("word", "reason"),
    [
        pytest.param("read", "0 found", id="read for reports"),
        pytest.param("first answer", NONE, id="its reports reading stopped"),
    ],
)
def test_a_document_read_or_stopped_for_reports_is_read_for_strategies_with_its_own_rows(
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
        assert run("strategies", data, *lists, client, FETCHED, KEY) == 0
    # Each kind reads a held document on its own: the reports' rows neither skip it nor stand in for its answer.
    assert any("The trust announced a plan." in content for content in asked)
    assert [row for row in rows_from(data, before) if row[0].startswith(CALL)] == [
        (CALL, "first answer for strategies", FOUND),
        (f"{CALL}#strategies-1", "record written", empty("what it aims to achieve", WORK, *LAST)),
        (CALL, "read for strategies", "1 found"),
    ]


@pytest.mark.parametrize("other", ["a-first", "z-last"])
def test_an_address_one_source_sets_aside_is_read_from_a_source_that_names_its_topic(
    tmp_path: Path, other: str
) -> None:
    # A source that names no topic gives the framework too, sorted before or after the framework's own source.
    watch_list, topic_list, data = tmp_path / "sources.toml", tmp_path / "tags.toml", tmp_path / "data"
    again = (
        f'\n[source.{other}]\nname = "Another list"\nurl = "{FRAMEWORK}"\nhow = "report-links"\nkind = "strategies"\n'
        f'links = [{{ url = "{FRAMEWORK}", title = "Example Framework 2025-2029" }}]\n'
    )
    watch_list.write_text(WATCH_LIST + STRATEGIES + again, encoding="utf-8")
    topic_list.write_text(TOPIC_LIST, encoding="utf-8")
    with service([], []) as client:
        assert run("strategies", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    # The other source's copy is set aside; the framework's own copy, with its topic, still gets its record.
    assert sum(FRAMEWORK in text for _, text in cards(data, "strategies")) == 1
