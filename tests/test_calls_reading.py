import datetime as dt
import json
import xml.etree.ElementTree as ET
from pathlib import Path

import httpx2
import pytest
from pydantic import ValidationError

from field_monitoring_pipeline.calls import SITE, run
from field_monitoring_pipeline.data.fetch import Fetched, code
from field_monitoring_pipeline.data.reading import ADDRESS
from field_monitoring_pipeline.data.record import read_card
from field_monitoring_pipeline.data.store import PAGE, store
from field_monitoring_pipeline.presentation.publish import address
from tests.samples import (
    CODE,
    EITI_ENTRY,
    EITI_RUN,
    EITI_TOPICS,
    FETCHED,
    IDENTIFIER,
    ITEM,
    KEY,
    LINK,
    NEXT_DAY,
    NO_MATCH,
    NOTE,
    PAGES,
    REASON,
    REPLIES,
    REPLY,
    ROW,
    RUN,
    STATUS,
    STORED,
    STUDY,
    VIEWS,
    WATCH_LIST,
    Answer,
    eiti,
    files,
    log,
    model_answer,
    portal,
    reply,
)

WHERE = "where: empty, because the model marked it not stated"
HERITAGE_CARD = f"calls/2026-09-27-future-proofing-sustainable-cultural-tourism-{code(IDENTIFIER)[:10]}.md"
# The four current calls of the recorded replies, in the order the reading takes them: by source, then identifier.
CURRENT = {
    IDENTIFIER: "Future-proofing sustainable cultural tourism",
    "HORIZON-CL2-2027-02-DEMOCRACY-09-two-stage": "Open topic on reinvigorating and shielding European democracy",
    "HORIZON-CL6-2026-04-GOVERNANCE-01": "Additional activities for the European Partnership of Agriculture of Data",
    "ISF-2026-TF2-AG-CYBER-DIGITAL": "Digital Investigations",
}


def reading_of(identifier: str, answer: httpx2.Response | Exception) -> Answer:
    # The model's reply to one call's reading, or the error its request meets.
    def special(request: httpx2.Request) -> httpx2.Response | None:
        if str(request.url) == ADDRESS and f"Title: {CURRENT[identifier]}".encode() in request.read():
            if isinstance(answer, Exception):
                raise answer
            return answer
        return None

    return special


def test_each_saved_call_without_a_card_is_read_once_and_in_order(
    tmp_path: Path, watch_list: Path, topic_list: Path
) -> None:
    read: list[bytes] = []
    no_area = REPLY.split(' --area "Europe"')[0] + " --area-not-stated"
    last = reading_of("ISF-2026-TF2-AG-CYBER-DIGITAL", model_answer(no_area))

    def watch(request: httpx2.Request) -> httpx2.Response | None:
        if str(request.url) == ADDRESS:
            read.append(request.read())
        return last(request)

    data = tmp_path / "data"
    with portal(watch) as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    assert len(read) == 4
    assert all(f"Title: {title}".encode() in body for title, body in zip(CURRENT.values(), read, strict=True))
    rows = log(data)
    assert [row[ITEM] for row in rows if row[STATUS] == "card written"] == list(CURRENT)
    assert [row[REASON] for row in rows if row[STATUS] == "card written"] == [NOTE] * 3 + [f"{NOTE}; {WHERE}"]
    reading_rows = [(row[ITEM], row[STATUS]) for row in rows if row[STATUS] in {"first answer", "card written"}]
    assert reading_rows == [(each, status) for each in CURRENT for status in ("first answer", "card written")]
    assert [row[REASON] for row in rows if row[STATUS] == "first answer"] == [REPLY] * 3 + [no_area]
    cards = sorted(name for name in files(data) if name.startswith("calls/"))
    assert cards == [
        "calls/2026-09-27-additional-activities-for-the-european-partnership-of-bec3f00136.md",
        "calls/2026-09-27-digital-investigations-36827741b5.md",
        "calls/2026-09-27-future-proofing-sustainable-cultural-tourism-b710c74df0.md",
        "calls/2026-09-27-open-topic-on-reinvigorating-and-shielding-european-7e9df70773.md",
    ]


def test_the_feed_is_built_from_every_card_after_the_reading(
    tmp_path: Path, watch_list: Path, topic_list: Path
) -> None:
    data = tmp_path / "data"
    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    cards = sorted(name for name in files(data) if name.startswith("calls/"))
    built = files(data)["feed.xml"]
    entries = ET.fromstring(built).findall("channel/item")
    assert [entry.findtext("link") for entry in entries] == [address(name) for name in cards]
    assert len(cards) == 4
    # Every recorded call carries the stored call's call title and description, so each card has the same three topics.
    assert [(category.get("domain"), category.text) for category in entries[0].findall("category")] == [
        ("topic", "AI-and-civic"),
        ("topic", "data-journalism"),
        ("topic", "civic-space"),
        ("mark", "primary"),
        ("mark", "secondary"),
    ]
    (data / "feed.xml").unlink()
    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED + dt.timedelta(days=1), KEY) == 0
    assert files(data)["feed.xml"] == built


def test_a_card_the_feed_cannot_read_is_left_out_logged_and_counted_and_the_feed_built_from_the_rest(
    tmp_path: Path, watch_list: Path, topic_list: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    capsys.readouterr()
    cards = sorted(name for name in files(data) if name.startswith("calls/"))
    # A card in an older shape: the funder as plain text, with no mark.
    old = files(data)[cards[0]].replace(b"funder: null", b'funder: "European Commission"', 1)
    assert old != files(data)[cards[0]]
    (data / cards[0]).write_bytes(old)

    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED + dt.timedelta(days=1), KEY) == 1
    entries = ET.fromstring(files(data)["feed.xml"]).findall("channel/item")
    assert [entry.findtext("link") for entry in entries] == [address(name) for name in cards[1:]]
    left_out = log(data)[-1]
    assert left_out[:REASON] == ["", "", "", "", address(cards[0]), NEXT_DAY, "left out of the feed"]
    assert left_out[REASON].startswith("pydantic_core._pydantic_core.ValidationError: ")
    assert "\nfunder\n" in left_out[REASON]
    assert capsys.readouterr().out.endswith(
        f"\nFeed: 3 cards, 1 left out\nPage: 3 calls, 0 reports, {len(log(data)) - 1} log rows\n{cards[0]}: {left_out[REASON]}\n"
    )
    assert files(data)[cards[0]] == old


@pytest.mark.parametrize(
    ("answer", "reason", "answers"),
    [
        pytest.param(
            httpx2.Response(503),
            "httpx2.HTTPStatusError: Server error '503 Service Unavailable'",
            [],
            id="refused",
        ),
        pytest.param(
            model_answer("No command line."),
            "ValueError: first answer: ",
            ["first answer", "second answer"],
            id="unusable twice",
        ),
    ],
)
def test_a_reading_that_fails_is_logged_counted_and_read_again_the_next_run(
    tmp_path: Path,
    watch_list: Path,
    topic_list: Path,
    capsys: pytest.CaptureFixture[str],
    answer: httpx2.Response,
    reason: str,
    answers: list[str],
) -> None:
    data = tmp_path / "data"
    with portal(reading_of(IDENTIFIER, answer)) as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 1
    out = capsys.readouterr().out
    assert "\nRead: 4 calls, 3 cards written, 0 set aside, 1 failed\n" in out
    [failed] = [row for row in log(data) if row[CODE] and row[STATUS] == "failed"]
    assert failed[:STATUS] == ROW
    assert failed[REASON].startswith(reason)
    assert [row[STATUS] for row in log(data) if row[ITEM] == IDENTIFIER] == ["saved", *answers, "failed"]
    assert f"{IDENTIFIER}: {failed[REASON]}\n" in out
    assert not any(name.endswith(f"{code(IDENTIFIER)[:10]}.md") for name in files(data))
    assert len(ET.fromstring(files(data)["feed.xml"]).findall("channel/item")) == 3

    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED + dt.timedelta(days=1), KEY) == 0
    assert capsys.readouterr().out.endswith(
        "\nRead: 1 call, 1 card written, 0 set aside, 0 failed\nFeed: 4 cards, 0 left out\n"
        f"Page: 4 calls, 0 reports, {len(log(data)) - 1} log rows\n"
    )
    assert log(data)[-1] == [*ROW[: LINK + 1], NEXT_DAY, "card written", NOTE]
    assert HERITAGE_CARD in files(data)


def test_any_other_error_in_a_reading_stops_the_run_and_keeps_what_was_written(
    tmp_path: Path, watch_list: Path, topic_list: Path
) -> None:
    data = tmp_path / "data"
    # An error the loops do not catch, as a connection's own fault would be, met by one call's request.
    reset = OSError("the connection was reset")
    with (
        portal(reading_of("HORIZON-CL2-2027-02-DEMOCRACY-09-two-stage", reset)) as client,
        pytest.raises(OSError, match="reset"),
    ):
        run("calls", data, watch_list, topic_list, client, FETCHED, KEY)
    rows = log(data)
    assert [row[ITEM] for row in rows if row[STATUS] == "card written"] == [IDENTIFIER]
    assert [name for name in files(data) if name.startswith("calls/")] == [HERITAGE_CARD]
    assert rows[-1][ITEM] == IDENTIFIER
    assert "feed.xml" not in files(data)
    assert not (tmp_path / SITE).exists()


def test_a_morning_with_no_key_saves_every_call_and_fails_every_reading(
    tmp_path: Path, watch_list: Path, topic_list: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    data = tmp_path / "data"
    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, "") == 4
    assert "\nRead: 4 calls, 0 cards written, 0 set aside, 4 failed\n" in capsys.readouterr().out
    assert [row[STATUS] for row in log(data)[1:] if row[CODE]] == ["saved"] * 4 + ["failed"] * 4
    assert not any(name.startswith("calls/") for name in files(data))


def test_a_card_that_cannot_be_written_stops_the_run_before_its_row(
    tmp_path: Path, watch_list: Path, topic_list: Path
) -> None:
    data = tmp_path / "data"
    data.mkdir()
    (data / "calls").write_bytes(b"")
    with portal() as client, pytest.raises(FileExistsError):
        run("calls", data, watch_list, topic_list, client, FETCHED, KEY)
    assert [row for row in log(data) if row[STATUS] == "card written"] == []
    assert log(data)[-1][STATUS] == "first answer"


def test_the_calls_are_read_by_source_then_identifier(tmp_path: Path, watch_list: Path, topic_list: Path) -> None:
    data = tmp_path / "data"
    record = json.loads((REPLIES / "stored_call.json").read_bytes())
    own, title = STORED["identifier"][0], STORED["title"][0]
    # Saved first, under a source that sorts after the portal's, with an identifier that sorts before the portal's calls.
    store(data, "calls", "zz-source", Fetched(own, PAGES + own, title, record), b"", FETCHED)
    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    assert [row[ITEM] for row in log(data) if row[STATUS] == "card written"] == [*CURRENT, own]
    # Its source is not on the watch list, so its card has only the topics its titles and description give.
    [card] = [text for name, text in files(data).items() if name.endswith(f"{code(own)[:10]}.md")]
    assert [topic.name for topic in read_card("calls", card.decode("utf-8")).topics] == [
        "AI-and-civic",
        "data-journalism",
        "civic-space",
    ]


@pytest.mark.parametrize(
    ("reply", "lacked"),
    [
        ({"choices": []}, "the reply held no choice"),
        ({"choices": [{"message": {"content": None}}]}, "the reply's message held no text"),
    ],
    ids=["no choice", "no content"],
)
def test_a_reply_with_no_text_twice_is_two_empty_answers_then_a_failed_row_and_the_run_goes_on(
    tmp_path: Path, watch_list: Path, topic_list: Path, reply: dict[str, object], lacked: str
) -> None:
    data = tmp_path / "data"
    democracy = "HORIZON-CL2-2027-02-DEMOCRACY-09-two-stage"
    with portal(reading_of(democracy, httpx2.Response(200, json=reply))) as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 1
    rows = [row for row in log(data) if row[ITEM] == democracy]
    assert [(row[STATUS], row[REASON]) for row in rows[1:5]] == [
        ("no text", lacked),
        ("first answer", ""),
        ("no text", lacked),
        ("second answer", ""),
    ]
    assert [row[STATUS] for row in rows] == ["saved", "no text", "first answer", "no text", "second answer", "failed"]
    assert rows[-1][REASON].startswith("ValueError: first answer: ")
    assert len([name for name in files(data) if name.startswith("calls/")]) == 3
    assert "feed.xml" in files(data)


def test_a_call_with_no_topic_is_set_aside_once_unread_and_counted(
    tmp_path: Path, watch_list: Path, topic_list: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    sent: list[bytes] = []

    def unmatched(request: httpx2.Request) -> httpx2.Response | None:
        if str(request.url) == ADDRESS:
            sent.append(request.read())
            return None
        if request.method != "POST":
            return None
        body = reply(request)
        # Its own title names no topic, and with no call title and no description nothing else can.
        for record in body["results"]:
            if record["metadata"]["identifier"][0] == IDENTIFIER:
                record["metadata"] |= {"callTitle": [], "descriptionByte": []}
        return httpx2.Response(200, json=body)

    data = tmp_path / "data"
    with portal(unmatched) as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    assert "\nRead: 4 calls, 3 cards written, 1 set aside, 0 failed\n" in capsys.readouterr().out
    assert [row for row in log(data) if row[STATUS] == "set aside"] == [[*ROW, "set aside", NO_MATCH]]
    assert not any(f"Title: {CURRENT[IDENTIFIER]}".encode() in body for body in sent)
    assert HERITAGE_CARD not in files(data)

    rows = log(data)
    with portal(unmatched) as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED + dt.timedelta(days=1), KEY) == 0
    assert "\nRead: 0 calls, 0 cards written, 0 set aside, 0 failed\n" in capsys.readouterr().out
    assert log(data)[len(rows) :] == [[*RUN, NEXT_DAY, "nothing new", "4 calls, 0 new, 0 failed"]]


def test_a_record_with_no_description_is_read_from_its_conditions_with_the_note_in_its_card_written_row(
    tmp_path: Path, watch_list: Path, topic_list: Path
) -> None:
    # As the portal served CERV-2026-CITIZENS-VALUES on 27 October 2026: its description an empty list.
    sent: list[str] = []

    def undescribed(request: httpx2.Request) -> httpx2.Response | None:
        if str(request.url) == ADDRESS:
            sent.append(json.loads(request.read())["messages"][0]["content"])
            return None
        if request.method != "POST":
            return None
        body = reply(request)
        for record in body["results"]:
            if record["metadata"]["identifier"][0] == IDENTIFIER:
                record["metadata"]["descriptionByte"] = []
        return httpx2.Response(200, json=body)

    data = tmp_path / "data"
    with portal(undescribed) as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    # The model is sent the call's conditions, whose text begins with its admissibility rules.
    [first, *_] = [content for content in sent if f"Title: {CURRENT[IDENTIFIER]}\n" in content]
    assert "Admissibility Conditions: Proposal page limit and layout" in first
    notes = {row[ITEM]: row[REASON] for row in log(data) if row[STATUS] == "card written"}
    # The stand-in model quotes the description, so the call's own note also says that sentence was not found.
    assert notes.pop(IDENTIFIER).endswith("; description: empty, because the source's record has none")
    assert notes == {identifier: NOTE for identifier in CURRENT if identifier != IDENTIFIER}
    assert HERITAGE_CARD in files(data)


def test_a_topic_list_that_cannot_be_read_stops_the_run_after_the_calls_are_stored(
    tmp_path: Path, watch_list: Path, topic_list: Path
) -> None:
    topic_list.write_text('[topics.governance]\nmark = "Secondary"\n', encoding="utf-8")
    data = tmp_path / "data"
    with portal() as client, pytest.raises(ValidationError, match=r"topics\.governance\.mark"):
        run("calls", data, watch_list, topic_list, client, FETCHED, KEY)
    assert [row[STATUS] for row in log(data)[1:]] == ["saved"] * 4 + ["successful"]
    assert not any(name.startswith("calls/") for name in files(data))
    assert "feed.xml" not in files(data)
    assert not (tmp_path / SITE).exists()


def test_a_topic_list_that_cannot_be_read_stops_a_quiet_morning_too(
    tmp_path: Path, watch_list: Path, topic_list: Path
) -> None:
    data = tmp_path / "data"
    with portal() as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    built, shown = files(data)["feed.xml"], (tmp_path / SITE / PAGE).read_bytes()
    topic_list.write_text('[topics.governance]\nmark = "Secondary"\n', encoding="utf-8")
    with portal() as client, pytest.raises(ValidationError, match=r"topics\.governance\.mark"):
        run("calls", data, watch_list, topic_list, client, FETCHED + dt.timedelta(days=1), KEY)
    assert log(data)[-1] == [*RUN, NEXT_DAY, "nothing new", "4 calls, 0 new, 0 failed"]
    # The feed and the page stay as the earlier run left them.
    assert files(data)["feed.xml"] == built
    assert (tmp_path / SITE / PAGE).read_bytes() == shown


def test_an_eiti_call_is_saved_as_its_page_alone_and_read_from_it_with_its_source_s_topic(
    tmp_path: Path, watch_list: Path, topic_list: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    watch_list.write_text(WATCH_LIST + EITI_ENTRY, encoding="utf-8")
    topic_list.write_text(EITI_TOPICS, encoding="utf-8")
    data = tmp_path / "data"
    with portal(eiti((REPLIES / "eiti_list.html").read_bytes())) as client:
        assert run("calls", data, watch_list, topic_list, client, FETCHED, KEY) == 0
    assert capsys.readouterr().out == (
        "EU Funding and Tenders Portal: 4 calls, 4 new, 0 failed\n"
        "EITI: 2 calls, 2 new, 0 failed\n"
        "Read: 6 calls, 6 cards written, 0 set aside, 0 failed\n"
        "Feed: 6 cards, 0 left out\n"
        f"Page: 6 calls, 0 reports, {len(log(data)) - 1} log rows\n"
    )
    assert sorted(name for name in files(data) if name.startswith("raw/eiti/")) == sorted(
        f"raw/eiti/{code(link)}.html" for link in (VIEWS, STUDY)
    )
    written = [row for row in log(data) if row[STATUS] == "card written"]
    assert [row[ITEM] for row in written] == [VIEWS, STUDY, *CURRENT]
    assert written[0][REASON].startswith(
        "opening date: empty, because this source's page has no field for it; "
        "budget: empty, because this source's page has no field for it"
    )
    assert [*EITI_RUN, "successful", "2 calls, 2 new, 0 failed"] in log(data)
    entries = ET.fromstring(files(data)["feed.xml"]).findall("channel/item")
    eiti_entries = [entry for entry in entries if entry.findtext("guid") in (code(VIEWS), code(STUDY))]
    assert [category.text for entry in eiti_entries for category in entry.findall("category")] == [
        "extractives-eiti",
        "primary",
    ] * 2
