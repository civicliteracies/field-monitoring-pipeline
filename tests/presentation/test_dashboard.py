import datetime as dt
from typing import NewType, TypeAliasType, get_args, get_type_hints

import pytest

from field_monitoring_pipeline.data.fetch import on_or_after
from field_monitoring_pipeline.data.layout import counted
from field_monitoring_pipeline.data.models import Deadline, Kind, Named, Opening, Quoted, ReportInstructions
from field_monitoring_pipeline.data.store import LogRow, LogStatus, held_status
from field_monitoring_pipeline.presentation.dashboard import GROUPS, closed_from, group, page
from tests.presentation.block import data_of
from tests.samples import CALL, REPORT

CALL_PATH = "calls/2026-10-15-identifying-user-focused-solutions-to-support-news-media-8cf6b3041b.md"
REPORT_PATH = "reports/2026-09-08-ark-solves-data-for-smallholder-farmers-1a2b3c4d5e.md"
KINDS: tuple[Kind, ...] = get_args(Kind.__value__)
CALL_WARNING = "This sentence was not found in the call."
# Where a report card's sentences were searched, by the instructions it was read with.
SEARCHED_IN = {"reports-v1": "report", "reports-held-v1": "document it was found in"}


def words(alias: object) -> set[str]:
    # Every word a status type holds, through the types it is made of; a held document's status is each word
    # `held_status` takes with each kind it can be read for.
    if isinstance(alias, TypeAliasType):
        return words(alias.__value__)
    if isinstance(alias, NewType):
        held = words(get_type_hints(held_status)["word"])
        return {f"{word} for {kind}" for word in held for kind in KINDS}
    if isinstance(alias, str):
        return {alias}
    return {word for part in get_args(alias) for word in words(part)}


# Every status the log can hold: the statuses a row is written with.
STATUSES = words(LogStatus)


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
    [shown] = data_of(page([(CALL_PATH, call)], [], []))["calls"]
    return shown["states"]


def test_every_status_the_log_can_hold_has_exactly_one_group() -> None:
    assert "first answer for reports" in STATUSES
    named = [word for words_ in GROUPS.values() for word in words_]
    assert sorted(named) == sorted(STATUSES)


@pytest.mark.parametrize(
    ("status", "named"),
    [
        *[(word, "errors") for word in ("failed", "turned away", "no text", "left out of the feed")],
        *[(f"{word} for {kind}", "errors") for word in ("failed", "turned away", "no text") for kind in KINDS],
        *[(word, "results") for word in ("saved", "report saved", "strategy saved", "project saved", "event saved")],
        *[(word, "results") for word in ("card written", "record written", "edition carded", "successful")],
        *[(f"read for {kind}", "results") for kind in KINDS],
        ("set aside", "set aside"),
        *[(word, "other") for word in ("nothing new", "first answer", "second answer", "ended", "no date stated")],
        ("edition already carded", "other"),
        *[(f"{word} for {kind}", "other") for word in ("first answer", "second answer") for kind in KINDS],
    ],
)
def test_each_status_shows_under_the_group_the_log_page_names(status: str, named: str) -> None:
    assert group(status) == named


def test_the_page_draws_each_group_once_by_the_name_the_log_rows_carry() -> None:
    assert [entry["key"] for entry in data_of(page([], [], []))["groups"]] == list(GROUPS)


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
    data = data_of(page([(CALL_PATH, call)], [(REPORT_PATH, report)], []))
    [shown_call] = data["calls"]
    [shown_report] = data["reports"]
    assert [(fact["label"], fact["warning"]) for fact in shown_call["facts"]] == [
        ("Funder", "This name was not found in the call."),
        *[(name, CALL_WARNING) for name in ("Opens", "Deadline", "Budget", "Summary", "Who can apply", "Where")],
    ]
    assert [fact["value"] for fact in shown_call["facts"]][:3] == ["Example Trust", "13 May 2027", "23 September 2027"]
    assert (shown_call["due"], shown_call["opens"]) == ("23 September 2027", "13 May 2027")
    assert [(fact["label"], fact["value"], fact["warning"]) for fact in shown_report["facts"]] == [
        ("Organisation", "ARK Solves", None),
        ("Who it was for", "smallholder farmers", None),
        ("Method", "a data platform", None),
        ("Results", "many", "This sentence was not found in the report."),
        ("How long it ran", "two years", None),
        ("Where", "the Philippines", None),
    ]
    assert shown_report["published"] == "8 September 2026"


@pytest.mark.parametrize("instructions", get_args(ReportInstructions.__value__))
def test_a_report_card_of_every_instructions_word_is_shown_as_written(instructions: ReportInstructions) -> None:
    report = REPORT.model_copy(
        update={"instructions": instructions, "area": Quoted(value="x", quote="Not there.", found=False)}
    )
    [shown] = data_of(page([], [(REPORT_PATH, report)], []))["reports"]
    assert shown["facts"][-1]["warning"] == f"This sentence was not found in the {SEARCHED_IN[instructions]}."
    assert shown["open"] == f"Open the {SEARCHED_IN[instructions]}"


def test_every_instructions_word_a_report_card_was_written_with_stays_readable() -> None:
    # Report cards are kept, so a word stays when its version is replaced: these are the words written so far.
    assert set(SEARCHED_IN) <= set(get_args(ReportInstructions.__value__))


def test_a_link_is_clickable_only_when_it_is_a_web_address_and_one_that_cannot_be_read_is_text() -> None:
    call = CALL.model_copy(update={"link": "javascript:alert(1)"})
    report = REPORT.model_copy(update={"link": "http://[abc"})
    links = ["javascript:alert(1)", "", "http://[abc", "https://e.org"]
    data = data_of(page([(CALL_PATH, call)], [(REPORT_PATH, report)], [row("failed", link=link) for link in links]))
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
    data = data_of(page([(CALL_PATH, call) for call in dated_calls], [], []))
    assert [call["title"] for call in data["calls"]] == ["Past", "Later", "A stays", "B stays"]
    [calls_view] = [view for view in data["views"] if view["key"] == "calls"]
    assert "by deadline, the earliest first, then the calls that stay open" in calls_view["text"]


def test_the_log_comes_as_runs_newest_first_each_row_with_its_group() -> None:
    rows = [row("set aside"), row("failed for reports"), row("card written", fetched="2026-12-09T06:00")]
    data = data_of(page([], [], rows))
    assert [(run["time"], [(r["status"], r["group"]) for r in run["rows"]]) for run in data["runs"]] == [
        ("9 Dec 2026, 06:00 UTC", [("card written", "results")]),
        ("8 Dec 2026, 06:00 UTC", [("set aside", "set aside"), ("failed for reports", "errors")]),
    ]
    assert data["last_run"] == {
        "time": "9 Dec 2026, 06:00 UTC",
        "parts": ["1 card written", "0 errors"],
    }


def test_the_last_run_counts_the_records_a_strategies_or_projects_run_writes() -> None:
    rows = [row("record written"), row("record written"), row("failed")]
    assert data_of(page([], [], rows))["last_run"]["parts"] == ["2 records written", "1 error"]
    # A run that wrote nothing still says so, once.
    assert data_of(page([], [], [row("failed")]))["last_run"]["parts"] == ["0 cards written", "1 error"]


def test_no_card_or_log_text_can_end_the_script_and_the_same_input_gives_the_same_page() -> None:
    call = CALL.model_copy(update={"title": "Grants </script><b>"})
    text = page([(CALL_PATH, call)], [], [row("set aside", "</script>")])
    assert text.count("</script>") == page([], [], []).count("</script>")
    assert data_of(text)["calls"][0]["title"] == "Grants </script><b>"
    assert text == page([(CALL_PATH, call.model_copy())], [], [row("set aside", "</script>")])


def test_each_search_hint_names_every_field_its_search_searches_and_no_other() -> None:
    data = data_of(page([(CALL_PATH, CALL)], [(REPORT_PATH, REPORT)], []))
    words_ = data["words"]
    assert words_["search_calls"] == "Search title, code, funder, budget, summary, who can apply, where"
    assert (
        words_["search_reports"]
        == "Search title, organisation, who it was for, method, results, how long it ran, where"
    )
    assert CALL.budget is not None and CALL.eligibility is not None
    searched = (CALL.title, CALL.identifier, CALL.budget.value, CALL.summary.value, CALL.eligibility.value, "Europe")
    assert data["calls"][0]["search"] == " ".join(text.lower() for text in searched)
    facts = (
        "ARK Solves",
        "smallholder farmers",
        "a data platform",
        "4 000 farmers reached",
        "two years",
        "the Philippines",
    )
    assert data["reports"][0]["search"] == " ".join(text.lower() for text in (REPORT.title, *facts))


def test_the_page_links_the_log_and_the_initiative_s_site_by_their_web_addresses() -> None:
    data = data_of(page([], [], []))
    log = "https://github.com/civicliteracies/field-monitoring-pipeline/blob/data/data/raw/log.csv"
    assert (data["log"], data["site"], data["words"]["site"]) == (log, "https://civicliteraci.es", "civicliteraci.es")


def test_a_count_of_days_reads_in_the_singular_for_one_as_the_run_s_counts_do() -> None:
    words_ = data_of(page([], [], []))["words"]
    shown = [counted(number, words_["day"], words_["days"]) for number in (0, 1, 2)]
    assert shown == ["0 days", "1 day", "2 days"]
