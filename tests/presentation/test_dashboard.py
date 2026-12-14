import datetime as dt
import re
import sys
import time
from types import SimpleNamespace
from typing import NewType, Self, TypeAliasType, cast, get_args, get_type_hints

import pytest

from field_monitoring_pipeline.data.fetch import on_or_after
from field_monitoring_pipeline.data.layout import counted
from field_monitoring_pipeline.data.models import Deadline, Kind, Named, Opening, Quoted, ReportInstructions, Topic
from field_monitoring_pipeline.data.store import Copy, HeldStatus, HeldStatusWord, LogRow, LogStatus, held_status
from field_monitoring_pipeline.presentation import dashboard, write
from field_monitoring_pipeline.presentation.dashboard import closed_from
from field_monitoring_pipeline.presentation.groups import GROUP_ENTRIES, GROUPS, group
from field_monitoring_pipeline.presentation.page_words import AGES, FRESH, LIMITS, LOG_SEARCHED, SOON, WINDOWS
from tests.presentation.block import built, data_of
from tests.samples import CALL, REPORT

CALL_PATH = "calls/2026-10-15-identifying-user-focused-solutions-to-support-news-media-8cf6b3041b.md"
REPORT_PATH = "reports/2026-09-08-ark-solves-data-for-smallholder-farmers-1a2b3c4d5e.md"
KINDS: tuple[Kind, ...] = get_args(Kind.__value__)
CALL_WARNING = "This sentence was not found in the call."
# Where a report card's sentences were searched, by the instructions it was read with.
SEARCHED_IN = {"reports-v1": "report", "reports-held-v1": "document it was found in"}


def words(alias: object) -> set[str]:
    # Every word a status type holds, through the types it is made of; a held document's status is each word
    # `held_status` takes with each kind it can be read for, as `held_status` writes it.
    if isinstance(alias, TypeAliasType):
        return words(alias.__value__)
    if isinstance(alias, NewType):
        return {held_status(word, kind) for word in HELD_WORDS for kind in KINDS}
    if isinstance(alias, str):
        return {alias}
    return {word for part in get_args(alias) for word in words(part)}


# The words `held_status` takes.
HELD_WORDS = cast("set[HeldStatusWord]", words(get_type_hints(held_status)["word"]))
# Every status the log can hold: the statuses a row is written with, those of a held document among them.
STATUSES = words(LogStatus)
HELD_STATUSES = words(HeldStatus)
# The words a held document's status carries, by the group the log page names.
HELD_GROUPS: dict[str, tuple[HeldStatusWord, ...]] = {
    "errors": ("failed", "turned away", "no text"),
    "results": ("read",),
    "other": ("first answer", "second answer"),
}


def row(status: str, title: str = "A title", link: str = "https://e.org", fetched: str = "2026-12-08T06:00") -> LogRow:
    return LogRow(
        code="abc",
        source="eiti",
        identifier="x",
        title=title,
        link=link,
        fetched=f"{fetched}:00+00:00",
        status=status,
        reason="",
    )


def dated(opening: dt.date | None, deadline: dt.date | None) -> list[list[str | None]]:
    call = CALL.model_copy(
        update={
            "opening": None if opening is None else Opening(date=opening, quote="Opens.", found=True),
            "deadline": Deadline(date=deadline, quote="Closes.", found=True),
        }
    )
    [shown] = data_of(built([(CALL_PATH, call)], [], []))["calls"]
    return shown["states"]


def test_every_status_the_log_can_hold_has_exactly_one_group() -> None:
    assert "first answer for reports" in STATUSES
    named = [word for words_ in GROUPS.values() for word in words_]
    assert sorted(named) == sorted(STATUSES)


@pytest.mark.parametrize(
    ("status", "named"),
    [
        *[(word, "errors") for word in ("failed", "turned away", "no text", "left out of the feed")],
        ("no format stated", "errors"),
        *[(word, "results") for word in ("saved", "report saved", "strategy saved", "project saved", "event saved")],
        *[(word, "results") for word in ("card written", "record written", "edition carded", "successful")],
        ("set aside", "set aside"),
        *[(word, "other") for word in ("nothing new", "first answer", "second answer", "ended", "no date stated")],
        ("edition already carded", "other"),
        *[(held_status(word, kind), named) for named, held in HELD_GROUPS.items() for word in held for kind in KINDS],
    ],
)
def test_each_status_shows_under_the_group_the_log_page_names(status: str, named: str) -> None:
    assert group(status) == named


def test_the_page_draws_each_group_once_by_the_name_the_log_rows_carry() -> None:
    assert [entry["key"] for entry in data_of(built([], [], []))["groups"]] == list(GROUPS)


def test_an_unknown_status_stops_the_build_with_the_status_named() -> None:
    with pytest.raises(ValueError, match="'carded' has no group"):
        group("carded")


def test_each_call_fact_and_each_report_fact_reaches_the_page_with_its_warning() -> None:
    def missed[Q: Quoted | Opening | Deadline](quoted: Q) -> Q:
        return quoted.model_copy(update={"found": False})

    assert CALL.opening is not None
    call = CALL.model_copy(
        update={"funder": Named(name="Example Trust", found=False), "opening": missed(CALL.opening)}
        | {name: missed(getattr(CALL, name)) for name in ("deadline", "budget", "summary", "eligibility", "area")}
    )
    report = REPORT.model_copy(update={"results": Quoted(value="many", quote="Many joined.", found=False)})
    data = data_of(built([(CALL_PATH, call)], [(REPORT_PATH, report)], []))
    [shown_call] = data["calls"]
    [shown_report] = data["reports"]
    assert [(fact["label"], fact["warning"]) for fact in shown_call["facts"]] == [
        ("Funder", "This name was not found in the call."),
        *[(name, CALL_WARNING) for name in ("Opens", "Deadline", "Budget", "Summary", "Who can apply", "Where")],
    ]
    assert [fact["value"] for fact in shown_call["facts"]][:3] == ["Example Trust", "13 May 2027", "23 September 2027"]
    date = shown_call["facts"][shown_call["date"]]
    assert (date["label"], date["value"], shown_call["deadline"]) == ("Deadline", "23 September 2027", "2027-09-23")
    assert [(fact["label"], fact["value"], fact["warning"]) for fact in shown_report["facts"]] == [
        ("Organisation", "ARK Solves", None),
        ("Who it was for", "smallholder farmers", None),
        ("Method", "a data platform", None),
        ("Results", "many", "This sentence was not found in the report."),
        ("How long it ran", "two years", None),
        ("Where", "the Philippines", None),
    ]
    assert (shown_report["date"]["label"], shown_report["date"]["value"]) == ("Published", "8 September 2026")
    assert shown_report["published"] == "2026-09-08"


@pytest.mark.parametrize("instructions", get_args(ReportInstructions.__value__))
def test_a_report_card_of_every_instructions_word_is_shown_as_written(instructions: ReportInstructions) -> None:
    report = REPORT.model_copy(
        update={"instructions": instructions, "area": Quoted(value="x", quote="Not there.", found=False)}
    )
    [shown] = data_of(built([], [(REPORT_PATH, report)], []))["reports"]
    assert shown["facts"][-1]["warning"] == f"This sentence was not found in the {SEARCHED_IN[instructions]}."
    assert shown["open"] == f"Open the {SEARCHED_IN[instructions]}"


def test_every_instructions_word_a_report_card_was_written_with_stays_readable() -> None:
    # Report cards are kept, so a word stays when its version is replaced: these are the words written so far.
    assert set(SEARCHED_IN) <= set(get_args(ReportInstructions.__value__))


def test_a_link_is_clickable_only_when_it_is_a_web_address_and_one_that_cannot_be_read_is_text() -> None:
    call = CALL.model_copy(update={"link": "javascript:alert(1)"})
    report = REPORT.model_copy(update={"link": "http://[abc"})
    links = ["javascript:alert(1)", "", "http://[abc", "https://e.org"]
    data = data_of(built([(CALL_PATH, call)], [(REPORT_PATH, report)], [row("failed", link=link) for link in links]))
    assert (data["calls"][0]["href"], data["reports"][0]["href"]) == (None, None)
    assert [each["href"] for each in data["runs"][0]["rows"]] == [None, None, None, "https://e.org"]
    assert [each["text"] for each in data["runs"][0]["rows"]] == ["A title"] * 4


def test_a_call_is_open_through_its_deadline_and_closed_from_the_next_day_as_the_collector_keeps_it() -> None:
    # Every day of a year around three deadlines, the last days of a month and of a year among them.
    for deadline in (dt.date(2027, 2, 28), dt.date(2027, 12, 31), dt.date(2028, 2, 29)):
        for offset in range(-200, 200):
            day = deadline + dt.timedelta(days=offset)
            assert on_or_after(deadline, day) == (day < closed_from(deadline))


@pytest.mark.parametrize(
    ("opening", "deadline", "states"),
    [
        (None, None, [[None, "open"]]),
        (None, dt.date(2027, 3, 1), [[None, "open"], ["2027-03-02", "closed"]]),
        (dt.date(2027, 2, 1), None, [[None, "forthcoming"], ["2027-02-01", "open"]]),
        (
            dt.date(2027, 2, 1),
            dt.date(2027, 3, 1),
            [[None, "forthcoming"], ["2027-02-01", "open"], ["2027-03-02", "closed"]],
        ),
        (
            dt.date(2027, 3, 1),
            dt.date(2027, 3, 1),
            [[None, "forthcoming"], ["2027-03-01", "open"], ["2027-03-02", "closed"]],
        ),
        # An opening after the deadline, a date misread: the call never reads open again.
        (dt.date(2027, 5, 13), dt.date(2027, 3, 1), [[None, "forthcoming"], ["2027-03-02", "closed"]]),
        (dt.date(2027, 3, 2), dt.date(2027, 3, 1), [[None, "forthcoming"], ["2027-03-02", "closed"]]),
    ],
)
def test_a_call_reads_forthcoming_open_and_closed_in_that_order_by_its_days(
    opening: dt.date | None, deadline: dt.date | None, states: list[list[str | None]]
) -> None:
    assert dated(opening, deadline) == states


def test_the_calls_come_by_deadline_as_the_page_says_then_those_that_stay_open() -> None:
    dated_calls = [
        CALL.model_copy(update={"title": t, "deadline": CALL.deadline.model_copy(update={"date": d})})
        for t, d in (
            ("Later", dt.date(2027, 6, 1)),
            ("Past", dt.date(2020, 1, 1)),
            ("B stays", None),
            ("A stays", None),
        )
    ]
    data = data_of(built([(CALL_PATH, call) for call in dated_calls], [], []))
    assert [call["title"] for call in data["calls"]] == ["Past", "Later", "A stays", "B stays"]
    [calls_view] = [view for view in data["views"] if view["key"] == "calls"]
    assert "by deadline, the earliest first, then the calls that stay open" in calls_view["text"]


def test_the_log_comes_as_runs_newest_first_each_row_with_its_group() -> None:
    rows = [row("set aside"), row("failed for reports"), row("card written", fetched="2026-12-09T06:00")]
    data = data_of(built([], [], rows))
    # A row holds its status as it was written and as it is shown, and its run holds the time once.
    shown = [(run["time"], [(r["status"], r["shown"], r["group"]) for r in run["rows"]]) for run in data["runs"]]
    assert shown == [
        ("9 December 2026, 06:00 UTC", [("card written", "Card written", "results")]),
        (
            "8 December 2026, 06:00 UTC",
            [("set aside", "Set aside", "set aside"), ("failed for reports", "Failed for reports", "errors")],
        ),
    ]
    assert all("time" not in r for run in data["runs"] for r in run["rows"])
    assert data["last_run"] == {
        "time": "9 December 2026, 06:00 UTC",
        "parts": ["1 card written", "0 errors"],
        "counts": {"errors": 0, "results": 1, "set aside": 0, "other": 0},
    }


def test_the_last_run_words_its_errors_as_the_errors_group_does(monkeypatch: pytest.MonkeyPatch) -> None:
    # The count of errors is worded once, by the group's own words.
    entries = [
        entry | {"one": "fault", "many": "faults"} if entry["key"] == "errors" else entry for entry in GROUP_ENTRIES
    ]
    monkeypatch.setattr(dashboard, "GROUP_ENTRIES", entries)
    assert data_of(built([], [], [row("failed")]))["last_run"]["parts"] == ["0 cards written", "1 fault"]
    assert data_of(built([], [], [row("set aside")]))["last_run"]["parts"] == ["0 cards written", "0 faults"]


def test_the_last_run_counts_the_records_a_strategies_or_projects_run_writes() -> None:
    rows = [row("record written"), row("record written"), row("failed")]
    assert data_of(built([], [], rows))["last_run"]["parts"] == ["2 records written", "1 error"]
    # A run that wrote nothing still says so, once.
    assert data_of(built([], [], [row("failed")]))["last_run"]["parts"] == ["0 cards written", "1 error"]


def test_no_card_or_log_text_can_end_the_script_and_the_same_input_gives_the_same_page() -> None:
    call = CALL.model_copy(update={"title": "Grants </script><b>"})
    text = built([(CALL_PATH, call)], [], [row("set aside", "</script>")])
    assert text.count("</script>") == built([], [], []).count("</script>")
    assert data_of(text)["calls"][0]["title"] == "Grants </script><b>"
    assert text == built([(CALL_PATH, call.model_copy())], [], [row("set aside", "</script>")])


def _clock(day: dt.date) -> SimpleNamespace:
    # The datetime module, its today and its now read on the day given.
    class Date(dt.date):
        @classmethod
        def today(cls) -> Self:
            return cls(day.year, day.month, day.day)

    class Datetime(dt.datetime):
        @classmethod
        def now(cls, tz: dt.tzinfo | None = None) -> Self:
            return cls(day.year, day.month, day.day, 12, tzinfo=tz)

        @classmethod
        def today(cls) -> Self:
            return cls.now()

    return SimpleNamespace(**(vars(dt) | {"date": Date, "datetime": Datetime}))


def _time(day: dt.date) -> SimpleNamespace:
    # The time module, its clock read at noon of the day given.
    moment = dt.datetime(day.year, day.month, day.day, 12, tzinfo=dt.UTC).timestamp()

    def localtime(seconds: float | None = None) -> time.struct_time:
        return time.localtime(moment if seconds is None else seconds)

    def gmtime(seconds: float | None = None) -> time.struct_time:
        return time.gmtime(moment if seconds is None else seconds)

    def strftime(form: str, at: time.struct_time | None = None) -> str:
        return time.strftime(form, localtime() if at is None else at)

    shown = {"time": lambda: moment, "localtime": localtime, "gmtime": gmtime, "strftime": strftime}
    return SimpleNamespace(**(vars(time) | shown))


def test_a_page_built_on_another_day_from_the_same_cards_log_and_topic_list_is_the_same(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = [row("card written"), row("failed", "A reason")]
    pages: list[str] = []
    # Every place a module of the project holds the clock, under whatever name: the module, a date, a time of day or
    # the time module.
    clocks = {id(dt): "module", id(dt.date): "date", id(dt.datetime): "datetime", id(time): "time"}
    held = [
        (module, name, clocks[id(value)])
        for path, module in list(sys.modules.items())
        if path.startswith("field_monitoring_pipeline")
        for name, value in list(vars(module).items())
        if id(value) in clocks
    ]
    assert {module for module, _, _ in held} >= {dashboard, write}
    for day in (dt.date(2026, 12, 9), dt.date(2031, 6, 1)):
        clock = _clock(day)
        given = {"module": clock, "date": clock.date, "datetime": clock.datetime, "time": _time(day)}
        # Each of them reads the day given, so a part of the page built from the day fails this wherever it is made.
        for module, name, kind in held:
            monkeypatch.setattr(module, name, given[kind])
        # A clock imported inside a function is the datetime module's own, taken when the function runs.
        monkeypatch.setattr(dt, "date", clock.date)
        monkeypatch.setattr(dt, "datetime", clock.datetime)
        pages.append(built([(CALL_PATH, CALL)], [(REPORT_PATH, REPORT)], rows))
    assert pages[0] == pages[1]


def test_each_search_hint_names_every_field_its_search_searches_and_no_other() -> None:
    data = data_of(built([(CALL_PATH, CALL)], [(REPORT_PATH, REPORT)], []))
    words_ = data["words"]
    assert words_["search_calls"] == "Search title, code, funder, budget, summary, who can apply, where"
    assert (
        words_["search_reports"]
        == "Search title, organisation, who it was for, method, results, how long it ran, where"
    )
    # A card holds no search text of its own: the block names the card's own fields its search searches, and the
    # card names the facts by their places among its facts.
    [call], [report] = data["calls"], data["reports"]
    assert (data["call_searched"], data["report_searched"]) == (["title", "identifier"], ["title"])
    assert [call["facts"][at]["label"] for at in call["searched"]] == [
        "Funder",
        "Budget",
        "Summary",
        "Who can apply",
        "Where",
    ]
    assert [report["facts"][at]["label"] for at in report["searched"]] == [
        "Organisation",
        "Who it was for",
        "Method",
        "Results",
        "How long it ran",
        "Where",
    ]
    assert "search" not in call and "search" not in report


def test_the_page_links_the_log_and_the_initiative_s_site_by_their_web_addresses() -> None:
    data = data_of(built([], [], []))
    log = "https://github.com/civicliteracies/field-monitoring-pipeline/blob/data/data/raw/log.csv"
    assert (data["log"], data["site"], data["words"]["site"]) == (log, "https://civicliteraci.es", "civicliteraci.es")


def test_a_count_of_days_reads_in_the_singular_for_one_as_the_run_s_counts_do() -> None:
    words_ = data_of(built([], [], []))["words"]
    shown = [counted(number, words_["day"], words_["days"]) for number in (0, 1, 2)]
    assert shown == ["0 days", "1 day", "2 days"]


def test_a_card_shows_its_heading_its_type_and_topics_by_name_and_two_brief_facts() -> None:
    funded = CALL.model_copy(update={"funder": Named(name="Example Trust", found=True)})
    data = data_of(built([(CALL_PATH, funded)], [(REPORT_PATH, REPORT)], []))
    [call], [report] = data["calls"], data["reports"]
    # A call's heading is its summary, held once, among its facts.
    assert (call["facts"][call["head"]]["value"], call["type"], call["topics"]) == (
        CALL.summary.value,
        "Grant",
        ["AI and civic life", "Data journalism"],
    )
    assert sum(CALL.summary.value in str(value) for value in call.values()) == 1
    assert [call["facts"][at]["label"] for at in call["brief"]] == ["Funder", "Budget"]
    # The facts the filters choose by are their places among the facts, so each fact is held once.
    assert [call["facts"][call[name]]["value"] for name in ("funder", "budget")] == [
        "Example Trust",
        CALL.budget.value if CALL.budget else None,
    ]
    assert (report["title"], report["type"], report["topics"]) == (
        REPORT.title,
        "Research or case study",
        ["Open data"],
    )
    assert "head" not in report
    assert [report["facts"][at]["label"] for at in report["brief"]] == ["Organisation", "Who it was for"]
    assert report["facts"][report["organisation"]]["value"] == "ARK Solves"


# The format shown for each way a copy is kept; every way has one.
SHOWN_FORMATS = {
    "wordpress": "Web page",
    "feed": "Web page",
    "html": "Web page",
    "pdf": "PDF",
    "docx": "Word file",
    "doc": "Word file",
    "xlsx": "Spreadsheet",
    "zip": "Packed file",
    "record": "Source's record",
}


@pytest.mark.parametrize("kept", sorted(words(Copy)))
def test_a_report_shows_the_format_of_the_copy_its_text_was_read_from(kept: Copy) -> None:
    [report] = data_of(built([], [(REPORT_PATH, REPORT)], [], {REPORT.identifier: kept}))["reports"]
    assert report["format"] == SHOWN_FORMATS[kept]
    assert set(SHOWN_FORMATS) == words(Copy)


def test_the_block_carries_the_days_windows_ages_limits_and_searched_fields_the_page_reads() -> None:
    data = data_of(built([], [], []))
    assert (data["soon"], data["fresh"], data["windows"]) == (
        [list(each) for each in SOON],
        list(FRESH),
        [list(each) for each in WINDOWS],
    )
    assert (data["ages"], data["limits"], data["log_searched"]) == (
        [list(each) for each in AGES],
        LIMITS,
        list(LOG_SEARCHED),
    )
    assert (SOON, FRESH, LIMITS) == (
        [(7, "er"), (30, "wa")],
        (30, "pu"),
        {"topics": 2, "rows": 4, "reason": 90, "cards": 5},
    )


def test_a_card_s_topic_no_longer_on_the_list_is_shown_as_the_list_wrote_it() -> None:
    gone = REPORT.model_copy(update={"topics": (*REPORT.topics, Topic(name="old-topic", mark="secondary"))})
    [report] = data_of(built([], [(REPORT_PATH, gone)], []))["reports"]
    assert report["topics"] == ["Open data", "old-topic"]
    assert data_of(built([], [(REPORT_PATH, gone)], []))["choices"]["report_topics"] == ["Open data", "old-topic"]


@pytest.mark.parametrize("key", ["open data", "GRANT", "Failed"])
def test_a_retired_topic_s_key_that_reads_as_another_word_of_the_page_is_built_with_no_meaning_of_its_own(
    key: str,
) -> None:
    # A topic off the list is shown by its key; its meaning is looked up among the listed topics' own words only.
    gone = REPORT.model_copy(update={"topics": (Topic(name=key, mark="secondary"),)})
    block = data_of(built([(CALL_PATH, CALL.model_copy(update={"topics": gone.topics}))], [(REPORT_PATH, gone)], []))
    assert [report["topics"] for report in block["reports"]] == [[key]]
    assert key not in block["topic_meanings"]


def test_a_report_whose_copy_is_not_found_has_its_format_not_stated() -> None:
    [report] = data_of(built([], [(REPORT_PATH, REPORT)], [], {REPORT.identifier: None}))["reports"]
    assert report["format"] is None


def test_a_report_with_no_word_on_its_copy_stops_the_build() -> None:
    # Every report has a word on its copy, its format or none; a report left out is a fault, never "not stated".
    with pytest.raises(KeyError, match=re.escape(REPORT.identifier)):
        built([], [(REPORT_PATH, REPORT)], [], {})
