"""A reports run over its sources: a WordPress site, a file, a list page, and one address two sources give.

Recorded pages and scripted model answers only, as for the reports run's other tests.
"""

import datetime as dt
import json
from pathlib import Path

import httpx2
import pytest

from field_monitoring_pipeline import loops
from field_monitoring_pipeline.calls import run
from field_monitoring_pipeline.data.fetch import NO_RECORD, Fetched
from field_monitoring_pipeline.data.reading import ADDRESS
from field_monitoring_pipeline.data.record import read_card
from field_monitoring_pipeline.data.store import Reading, Saved, cards, store, store_reading
from tests.samples import (
    FETCHED,
    FROM,
    ITEM,
    KEY,
    NO_LINE,
    REPLIES,
    STATUS,
    TOPIC_LIST,
    WATCH_LIST,
    files,
    kept,
    log,
    model_answer,
    pdf,
    rows_from,
    rows_stored,
    scripted,
)
from tests.test_calls_reports import (
    JOURNALISM_PAGE,
    OWN_NOTES,
    PAGES,
    PUBLISHED,
    REPORTS,
    ROADS_PAGE,
    SITE,
    TRAINED,
    TRUST,
    WORKED,
    answer,
    service,
)

STORIES = "https://data.org/wp-json/wp/v2/story"
TRAINING = SITE + "files/training.pdf"
WIDER = f"""
[source.data-org-stories]
name = "data.org stories"
url = "{STORIES}"
how = "report-wordpress"
kind = "reports"
since = 2024-08-05

[source.field-files]
name = "Example files"
url = "{SITE}files"
how = "report-links"
kind = "reports"
links = [{{ url = "{TRAINING}" }}]
"""


def test_a_reports_run_reads_a_wordpress_source_and_a_pdf_and_asks_only_the_source_again(tmp_path: Path) -> None:
    watch_list, topic_list, data = tmp_path / "sources.toml", tmp_path / "tags.toml", tmp_path / "data"
    watch_list.write_text(WATCH_LIST + WIDER, encoding="utf-8")
    topic_list.write_text(TOPIC_LIST, encoding="utf-8")
    asked: list[str] = []
    fetched: list[httpx2.URL] = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        if str(request.url) == ADDRESS:
            assert request.headers["Authorization"] == f"Bearer {KEY}"
            asked.append(json.loads(request.read())["messages"][0]["content"])
            return model_answer(answer(asked[-1]))
        fetched.append(request.url)
        if request.url.path == "/wp-json/wp/v2/story":
            # data.org's recorded answer, three stories over two pages, with the page count WordPress sends.
            content = (REPLIES / f"wordpress_stories_page_{request.url.params['page']}.json").read_bytes()
            return httpx2.Response(200, content=content, headers={"X-WP-TotalPages": "2"})
        if str(request.url) == TRAINING:
            return httpx2.Response(200, content=pdf(TRAINED, WORKED, title="Data journalism training"))
        # Each story's own page, which is stored beside its record.
        assert request.url.path.startswith("/stories/")
        return httpx2.Response(200, content=b"<html><body>A story.</body></html>")

    with httpx2.Client(transport=httpx2.MockTransport(handler)) as client:
        assert run("reports", data, watch_list, topic_list, client, FETCHED, KEY) == 0
        # Both pages of the WordPress answer, each story's page, then the one file.
        assert [url.path for url in fetched] == [
            "/wp-json/wp/v2/story",
            "/wp-json/wp/v2/story",
            "/stories/ark-solves/",
            "/stories/khushi-baby/",
            "/stories/artpark/",
            "/files/training.pdf",
        ]
        assert [
            (row[1], row[2]) for row in rows_from(data, 1) if row[1] in ("successful", "failed", "nothing new")
        ] == [
            ("successful", "3 reports, 3 new, 0 failed"),
            ("successful", "1 report, 1 new, 0 failed"),
        ]
        # The tests' topic list holds none of the three stories; the PDF is titled by its file and read by its pages.
        assert [row[1] for row in rows_from(data, 1) if row[1] in ("set aside", "first answer", "card written")] == [
            "set aside",
            "set aside",
            "set aside",
            "first answer",
            "card written",
        ]
        assert len(asked) == 1
        assert asked[0].count(f"Title: Data journalism training\n{TRAINED}") == 1
        [(_, text)] = cards(data, "reports")
        made = read_card("reports", text)
        assert (made.title, made.identifier, made.published) == ("Data journalism training", TRAINING, None)
        names = sorted(
            name.rsplit(".", 2)[-2] + "." + name.rsplit(".", 1)[-1] for name in files(data) if "/raw/" in "/" + name
        )
        assert sum(name.endswith("wordpress.json") for name in names) == 3
        assert sum(name.endswith(".pdf") for name in names) == 1
        # Run again: the source is asked again, both pages; no page, no file and no reading a second time.
        before, held = len(log(data)), kept(data)
        fetched.clear()
        assert run("reports", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    assert [url.path for url in fetched] == ["/wp-json/wp/v2/story", "/wp-json/wp/v2/story"]
    assert rows_from(data, before) == [
        ("", "nothing new", "3 reports, 0 new, 0 failed"),
        ("", "nothing new", "1 report, 0 new, 0 failed"),
    ]
    assert (len(asked), kept(data)) == (1, held)


def test_a_list_page_with_a_link_that_cannot_be_read_is_the_source_s_failed_run(tmp_path: Path) -> None:
    watch_list, topic_list, data = tmp_path / "sources.toml", tmp_path / "tags.toml", tmp_path / "data"
    listing = f"""
[source.field-list]
name = "Example list"
url = "{SITE}reports/"
how = "report-page"
kind = "reports"
path = "/reports/"
"""
    watch_list.write_text(WATCH_LIST + listing + REPORTS, encoding="utf-8")
    topic_list.write_text(TOPIC_LIST, encoding="utf-8")
    pages = PAGES | {SITE + "reports/": b'<html><a href="http://example.org:port/reports/a">A report</a></html>'}
    with service([], pages=pages) as client:
        # The list's source fails, and the next source is still searched and read.
        assert run("reports", data, watch_list, topic_list, client, FETCHED, KEY) == 1
    first = rows_from(data, 1)[0]
    assert (first[1], first[2].split(":")[0]) == ("failed", "httpx2.InvalidURL")
    assert (JOURNALISM_PAGE, "card written", "; ".join(OWN_NOTES)) in rows_from(data, 1)


# Only the second source's copy holds these words: in the title written by hand for its link, and in a call's page.
SECOND = "the second copy"
# The reports' source again under another name, its link to the journalism page given a title by hand.
AGAIN = REPORTS.replace("field-reports", "field-reports-again").replace(
    f'{{ url = "{JOURNALISM_PAGE}" }}', f'{{ url = "{JOURNALISM_PAGE}", title = "Data journalism training, {SECOND}" }}'
)


def two_sources(folder: Path) -> tuple[Path, Path]:
    # Two reports' sources that give the same two addresses.
    watch_list, topic_list = folder / "sources.toml", folder / "tags.toml"
    watch_list.write_text(WATCH_LIST + REPORTS + AGAIN, encoding="utf-8")
    topic_list.write_text(TOPIC_LIST, encoding="utf-8")
    return watch_list, topic_list


def held_twice(data: Path) -> Path:
    # One call's page two sources saved, each its own copy.
    for source, more in (("eiti", ""), ("eu", f"<p>This is {SECOND}.</p>")):
        page = f"<html><p>{PUBLISHED}</p>{more}</html>".encode()
        store(data, "calls", source, Fetched(TRUST, TRUST, "A call", NO_RECORD), page, FETCHED)
    return data


def copies(data: Path, start: int, address: str) -> list[tuple[str, str]]:
    # The log's rows about one address from the given one on, each by the source of the copy it is about and its status.
    return [(row[FROM], row[STATUS]) for row in log(data)[start:] if row[ITEM] == address]


def first_copy_unusable(content: str) -> str:
    # A first copy's reading gets no usable answer; the second copy, told by its own words, gets the scripted one.
    scripted(content, TRAINED, PUBLISHED)
    return answer(content) if SECOND in content else NO_LINE


def test_an_address_two_sources_give_is_saved_by_each_and_read_once(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    asked: list[str] = []
    with service(asked) as client:
        assert run("reports", data, *two_sources(tmp_path), client, FETCHED, KEY) == 0
    # Each source keeps its copy; the reading and the card are the address's, once. A copy set aside does not stand
    # for the other source's, which names its own topics, so each copy of the other address is checked.
    assert [copies(data, 1, address) for address in (JOURNALISM_PAGE, ROADS_PAGE)] == [
        [
            ("field-reports", "report saved"),
            ("field-reports-again", "report saved"),
            ("field-reports", "first answer"),
            ("field-reports", "card written"),
        ],
        [
            ("field-reports", "report saved"),
            ("field-reports-again", "report saved"),
            ("field-reports", "set aside"),
            ("field-reports-again", "set aside"),
        ],
    ]
    assert (JOURNALISM_PAGE, "card written", "; ".join(OWN_NOTES)) in rows_from(data, 1)
    assert (len(asked), len(cards(data, "reports"))) == (1, 1)
    # Only the copies tried are counted: three of the four saved.
    assert "Read: 3 reports, 1 card written, 2 set aside, 0 failed\n" in capsys.readouterr().out


class StoppedError(Exception):
    pass


def test_a_copy_the_other_source_saved_of_an_address_set_aside_is_checked_by_the_next_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = tmp_path / "data"

    def stopped(data: Path, item: Saved, fetched: dt.datetime, status: Reading, reason: str) -> None:
        # The run stops right after its first set aside row is written, before the other source's copy is checked.
        store_reading(data, item, fetched, status, reason)
        if status == "set aside":
            raise StoppedError

    monkeypatch.setattr(loops, "store_reading", stopped)
    with service([]) as client, pytest.raises(StoppedError):
        run("reports", data, *two_sources(tmp_path), client, FETCHED, KEY)
    monkeypatch.undo()
    with service([]) as client:
        assert run("reports", data, *two_sources(tmp_path), client, FETCHED, KEY) == 0
    # Each source names its own topics: the first copy's set aside leaves the other source's copy to the next run.
    assert copies(data, 1, ROADS_PAGE) == [
        ("field-reports", "report saved"),
        ("field-reports-again", "report saved"),
        ("field-reports", "set aside"),
        ("field-reports-again", "set aside"),
    ]


def test_a_held_document_two_sources_saved_is_read_once(
    tmp_path: Path, watch_list: Path, topic_list: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = held_twice(tmp_path / "data")
    asked: list[str] = []
    with service(asked) as client:
        assert run("reports", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    assert copies(data, rows_stored(held_twice), TRUST) == [
        ("eiti", "first answer for reports"),
        ("eiti", "read for reports"),
    ]
    assert (len(asked), len(cards(data, "reports"))) == (1, 1)
    # The copy skipped is not counted as read.
    assert "Held documents: 1 read, 1 card written, 0 failed\n" in capsys.readouterr().out


def test_an_address_two_sources_give_is_read_from_the_second_copy_when_the_first_reading_fails(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    asked: list[str] = []
    with service(asked, first_copy_unusable) as client:
        assert run("reports", data, *two_sources(tmp_path), client, FETCHED, KEY) == 1
    # The first copy's reading fails and has its rows; the second copy is then read, and the address has its card.
    assert copies(data, 1, JOURNALISM_PAGE) == [
        ("field-reports", "report saved"),
        ("field-reports-again", "report saved"),
        ("field-reports", "first answer"),
        ("field-reports", "second answer"),
        ("field-reports", "failed"),
        ("field-reports-again", "first answer"),
        ("field-reports-again", "card written"),
    ]
    [(_, text)] = cards(data, "reports")
    assert (len(asked), read_card("reports", text).title) == (3, f"Data journalism training, {SECOND}")
    # Each copy tried is counted as an item of the run, beside each copy of the other report, set aside.
    assert "Read: 4 reports, 1 card written, 2 set aside, 1 failed\n" in capsys.readouterr().out


def test_a_held_document_two_sources_saved_is_read_from_the_second_copy_when_the_first_reading_fails(
    tmp_path: Path, watch_list: Path, topic_list: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = held_twice(tmp_path / "data")
    asked: list[str] = []
    with service(asked, first_copy_unusable) as client:
        assert run("reports", data, watch_list, topic_list, client, FETCHED, KEY) == 1
    assert copies(data, rows_stored(held_twice), TRUST) == [
        ("eiti", "first answer for reports"),
        ("eiti", "second answer for reports"),
        ("eiti", "failed for reports"),
        ("eu", "first answer for reports"),
        ("eu", "read for reports"),
    ]
    assert (len(asked), len(cards(data, "reports"))) == (3, 1)
    assert "Held documents: 1 read, 1 card written, 1 failed\n" in capsys.readouterr().out
