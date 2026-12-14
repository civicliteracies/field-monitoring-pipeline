"""The page's script, run on a fixed day: what it decides from the reader's day, and what it draws from the block."""

import re
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from field_monitoring_pipeline.data.layout import counted
from field_monitoring_pipeline.data.models import Named
from field_monitoring_pipeline.data.reports import NAMES
from field_monitoring_pipeline.presentation.page_help import STATUS_MEANINGS, help_panel
from field_monitoring_pipeline.presentation.page_words import (
    AGES,
    CALL_FIELDS,
    CALL_SEARCHED,
    FRESH,
    LIMITS,
    REPORT_FIELDS,
    REPORT_SEARCHED,
    SOON,
    WINDOWS,
    WORDS,
)
from tests.presentation.block import LISTED, built, data_of
from tests.presentation.page_samples import (
    CALLS,
    REPORTS,
    ROW,
    ROWS,
    TOPICS,
    a_call,
    a_report,
    cards,
    chosen,
    log_rows,
    probe,
    quoted,
)
from tests.presentation.test_dashboard import row
from tests.samples import CALL, REPORT

if TYPE_CHECKING:
    from field_monitoring_pipeline.data.store import Copy


def test_a_call_s_state_and_its_deadline_windows_are_counted_on_the_reader_s_day(tmp_path: Path) -> None:
    states, windows = probe(tmp_path, "[options('cs'), options('cd')]")
    assert states == [["", "All"], ["open", "Open (3)"], ["forthcoming", "Forthcoming (1)"], ["closed", "Closed (1)"]]
    # Every call not closed counts in a window its deadline falls within, a forthcoming one included.
    assert windows == [
        ["", "All"],
        *[[str(days), f"{name} ({n})"] for (days, name), n in zip(WINDOWS, (2, 3, 4), strict=True)],
    ]


def test_a_deadline_s_days_are_marked_by_the_nearest_window_they_fall_in_and_plain_beyond(tmp_path: Path) -> None:
    # The calls come by deadline: the closed one first.
    closed, *marks = probe(tmp_path, "C.map(days)")
    styles = [style for _, style in SOON]
    assert [(mark.split('"')[1], mark.split(">")[1].split("<")[0]) for mark in marks[:3]] == [
        (f"tag p-{styles[0]} def", "5 days"),
        (f"tag p-{styles[1]} def", "18 days"),
        ("tag p- def", "40 days"),
    ]
    # A closed call shows no days.
    assert closed == ""


def test_a_report_s_age_is_worded_from_the_block_and_a_report_of_the_day_is_today_and_new(tmp_path: Path) -> None:
    ages, new = probe(tmp_path, "[R.map(ago).map(m=>m&&m.split('>')[1].split('<')[0]), R.map(isNew)]")
    assert ages == ["today", "1 day ago", "1 month ago", "1 year ago", ""]
    assert new == [True, True, False, False, False]
    assert (FRESH[0], [unit for _, unit, _, _ in AGES]) == (30, [1, 30.4, 365])


def test_a_not_stated_choice_is_offered_only_when_an_item_does_not_state_the_value(tmp_path: Path) -> None:
    years, formats, funders, organisations = probe(
        tmp_path, "[options('ry'), options('rf'), options('cf'), options('ro')]"
    )
    assert years == [["", "All"], ["2026", "2026 (3)"], ["2025", "2025 (1)"], ["-", "Not stated (1)"]]
    assert formats == [["", "All"], ["Web page", "Web page (5)"]]
    assert funders == [["", "All"], ["=Example Fund", "Example Fund (4)"], ["-", "Not stated (1)"]]
    assert organisations[-1] == ["-", "Not stated (1)"]
    unformatted = probe(tmp_path, "options('rf')", kept=dict.fromkeys(report.identifier for _, report in REPORTS))
    assert unformatted == [["", "All"], ["-", "Not stated (5)"]]
    stated = probe(tmp_path, "[options('cf'), options('ro')]", calls=CALLS[:1], reports=REPORTS[:1])
    assert [choices[-1][0] for choices in stated] == ["=Example Fund", "=ARK Solves"]
    # A funder or an organisation named as a mark is chosen by its name, apart from the items that state none.
    named = [a_call(1, 5, funder=Named(name="-", found=True)), a_call(2, 5, funder=Named(name="+", found=True))]
    named += [a_call(3, 5, funder=None)]
    picked = probe(tmp_path, chosen("cl", [("cf", "=-"), ("cf", "=+"), ("cf", "-")]), calls=named)
    assert picked == [1, 1, 1]


def test_a_topic_off_the_list_shows_no_meaning_though_its_key_reads_as_a_status(tmp_path: Path) -> None:
    # "failed" is a status a reader can point at; a card's old topic of that name is not that status.
    gone = TOPICS[:1] + (TOPICS[0].model_copy(update={"name": "failed"}),)
    drawn = probe(tmp_path, "topics(R[0])", reports=[a_report(1, 0, topics=gone)])
    marks = {
        word: meaning
        for meaning, word in re.findall(r'class="tag p-[^"]*"(?: data-def="([^"]*)")?[^>]*>([^<]*)<', drawn)
    }
    assert (bool(marks["Open data"]), marks["failed"]) == (True, "")


def test_a_choice_and_its_count_are_worded_in_the_form_the_block_gives(tmp_path: Path) -> None:
    block = data_of(built(CALLS, REPORTS, ROWS))
    block["words"]["choice"] = "{}: {}"
    assert probe(tmp_path, "options('cs')[1]", block=block) == ["open", "Open: 3"]


def test_going_to_a_view_by_its_button_shows_it_unfiltered(tmp_path: Path) -> None:
    calls, reports = probe(
        tmp_path,
        "(type('ct','Tender'),type('rt','Evaluation'),type('rq','x'),click('ov',{go:'calls'}),click('ov',{go:'reports'}),"
        "[[el('ct').value,el('cl').innerHTML.split('<article').length-1],"
        "[el('rt').value,el('rq').value,el('rl').innerHTML.split('<article').length-1]])",
    )
    assert (calls, reports) == (["", 5], ["", "", 5])


def test_each_filter_shows_only_the_items_of_its_choice(tmp_path: Path) -> None:
    # Every choice is one some items have and some have not, so a filter that chose nothing, or by another's choice,
    # would give another count.
    calls = {
        ("cs", "open"): 3,
        ("cs", "forthcoming"): 1,
        ("cs", "closed"): 1,
        ("ct", "Tender"): 1,
        ("ct", "Grant"): 4,
        ("cp", "Transparency"): 4,
        ("cp", "Civic tech"): 4,
        ("cf", "=Example Fund"): 4,
        ("cf", "-"): 1,
        ("cd", "30"): 2,
        ("cd", "90"): 3,
        ("cb", "+"): 4,
        ("cb", "-"): 1,
        ("cq", "CALL-3"): 1,
    }
    reports = {
        ("rt", "Evaluation"): 1,
        ("rt", "Research or case study"): 4,
        ("ro", "=ARK Solves"): 3,
        ("ro", "=Other Org"): 1,
        ("ro", "-"): 1,
        ("rp", "Civic tech"): 1,
        ("rp", "Open data"): 4,
        ("ry", "2026"): 3,
        ("ry", "2025"): 1,
        ("ry", "-"): 1,
        ("rf", "Web page"): 3,
        ("rf", "PDF"): 1,
        ("rf", "-"): 1,
        ("rq", "Other ORG"): 1,
    }
    kept: dict[str, Copy | None] = {
        f"report-{number}": copy for number, copy in enumerate(("html", "html", "pdf", "html", None), 1)
    }
    shown = probe(tmp_path, f"[{chosen('cl', list(calls))},{chosen('rl', list(reports))}]", kept=kept)
    assert shown == [list(calls.values()), list(reports.values())]
    counts = probe(
        tmp_path, "(type('ct','Tender'),type('rt','Evaluation'),[el('cn').textContent,el('rn').textContent])"
    )
    assert counts == ["1 of 5 calls", "1 of 5 reports"]


def test_each_search_finds_a_card_by_each_field_the_block_names_for_it_in_any_letters(tmp_path: Path) -> None:
    facts = {name: quoted(f"Zebra {name}") for name in (*CALL_SEARCHED, *REPORT_SEARCHED)}
    call: dict[str, Any] = {name: facts[name] for name in CALL_SEARCHED}
    call["funder"] = Named(name="Zebra funder", found=True)
    calls = [a_call(1, 5), a_call(2, 5, title="Zebra title", **call)]
    reports = [a_report(1, 0), a_report(2, 0, title="Zebra title", **{name: facts[name] for name in REPORT_SEARCHED})]
    assert (list(CALL_FIELDS), list(REPORT_FIELDS)) == (["title", "identifier"], ["title"])
    by_call = ["zebra TITLE", "CALL-2", *(f"zebra {name}" for name in CALL_SEARCHED)]
    by_report = ["zebra TITLE", *(f"zebra {name}" for name in REPORT_SEARCHED)]
    found = probe(
        tmp_path,
        f"[{chosen('cl', [('cq', words) for words in by_call])},{chosen('rl', [('rq', words) for words in by_report])},"
        f"{chosen('ov', [('gq', words) for words in (*by_call, *by_report, 'REPORT-2', 'in no card')])}]",
        calls=calls,
        reports=reports,
    )
    # The search of every card finds the call and the report by a word both hold, one of them by its own, and no
    # report by its code, which the reports' search does not search.
    both = len({"zebra TITLE", *(f"zebra {name}" for name in set(CALL_SEARCHED) & set(REPORT_SEARCHED))})
    everywhere = [2 if words in by_call and words in by_report else 1 for words in (*by_call, *by_report)]
    assert found == [[1] * len(by_call), [1] * len(by_report), [*everywhere, 0, 0]]
    assert everywhere.count(2) == 2 * both


def test_a_search_of_every_card_counts_what_it_finds_and_says_when_it_finds_none(tmp_path: Path) -> None:
    found, none = probe(
        tmp_path, "[(type('gq','call-1'),el('ov').innerHTML),(type('gq','in no card'),el('ov').innerHTML)]"
    )
    assert re.findall(r'<div class="lab first">([^<]*)</div>', found) == ["1 call", "0 reports"]
    assert WORDS["no_call_found"] not in found
    assert WORDS["no_report_found"] in found
    assert re.findall(r'<div class="lab first">([^<]*)</div>', none) == ["0 calls", "0 reports"]
    assert WORDS["no_call_found"] in none


def test_a_deadline_s_mark_and_windows_and_a_report_s_age_change_on_their_limit_days(tmp_path: Path) -> None:
    calls = [a_call(number, closes) for number, closes in enumerate((-1, 0, 7, 8, 30, 31))]
    reports = [a_report(1, 30), a_report(2, 31)]
    states, marks, within, ages, new = probe(
        tmp_path,
        "[C.map(st), C.map(days).map(m=>m&&m.split('\"')[1]+' '+m.split('>')[1].split('<')[0]), "
        "(type('cd','30'),{0}), R.map(ago).map(m=>m.split('>')[1].split('<')[0]), R.map(isNew)]".replace(
            "{0}", cards("cl")
        ),
        calls=calls,
        reports=reports,
    )
    # A call is open on its deadline's own day, and closed from the day after.
    assert states == ["closed", "open", "open", "open", "open", "open"]
    styles = [style for _, style in SOON]
    assert marks == [
        "",
        f"tag p-{styles[0]} def 0 days",
        f"tag p-{styles[0]} def 7 days",
        f"tag p-{styles[1]} def 8 days",
        f"tag p-{styles[1]} def 30 days",
        "tag p- def 31 days",
    ]
    assert within == 4
    assert (ages, new) == (["30 days ago", "1 month ago"], [True, False])


def test_a_run_card_hides_the_rows_past_its_limit_and_says_how_many_or_what_opening_it_shows(tmp_path: Path) -> None:
    long = row("failed", fetched="2026-12-07T06:00")
    long["reason"] = "x" * (LIMITS["reason"] + 1)
    rows = [
        *[row("failed", fetched="2026-12-08T06:00")] * (LIMITS["rows"] + 2),
        long,
        row("set aside", fetched="2026-12-06T06:00"),
    ]
    hidden, labels = probe(
        tmp_path,
        "[D.runs.map(run=>runCard(run).split('class=\"lr rest').length-1), "
        "D.runs.map(run=>runCard(run).split('data-shut=\"')[1].split('\"')[0])]",
        rows=rows,
    )
    assert hidden == [2, 0, 0]
    assert labels == ["See more (2 more rows)", "See more", "See details"]


def test_a_log_row_shows_its_run_s_time_and_its_status_as_shown_with_the_meaning_of_the_one_written(
    tmp_path: Path,
) -> None:
    rows = [row("failed", fetched="2026-12-08T06:00"), row("set aside", fetched="2026-12-07T06:00")]
    block = data_of(built([], [], rows))
    # The shown word is the block's to give: the script draws it and never reads the written status back from it.
    block["runs"][0]["rows"][0]["shown"] = "Shown otherwise"
    drawn = probe(tmp_path, "D.runs.map(run=>runCard(run))", block=block)
    assert [re.findall(r'<div class="rd">([^<]*)</div>', card) for card in drawn] == [
        ["8 December 2026, 06:00 UTC · x"],
        ["7 December 2026, 06:00 UTC · x"],
    ]
    [mark] = re.findall(r'<span class="tag p-er def" data-def="([^"]*)" tabindex="0">([^<]*)</span>', drawn[0])
    assert mark == (STATUS_MEANINGS["failed"], "Shown otherwise")


def test_the_header_and_the_tiles_show_the_last_run_s_counts_as_the_block_gives_them(tmp_path: Path) -> None:
    rows = [row("failed"), row("card written"), row("card written"), row("nothing new")]
    block = data_of(built([], [], rows))
    assert block["last_run"]["counts"] == {"errors": 1, "results": 2, "set aside": 0, "other": 1}
    # The tiles show the counts the block gives, and count no row again.
    block["last_run"]["counts"]["errors"] = 7
    header, tiles = probe(tmp_path, "[el('stl').innerHTML, el('lt').innerHTML]", block=block)
    assert "<b>8 December 2026, 06:00 UTC</b> · 2 cards written · 1 error · " in header
    assert re.findall(r'data-set="([^"]*)".*?<span class="v v-\w+">(\d+)</span>', tiles) == [
        ("errors", "7"),
        ("results", "2"),
        ("set aside", "0"),
    ]
    assert tiles.count("last run, 8 December 2026, 06:00 UTC") == 3


def test_a_page_with_no_run_says_so_and_shows_no_tile(tmp_path: Path) -> None:
    assert probe(tmp_path, "[el('stl').textContent, el('lt').innerHTML]", rows=[]) == [WORDS["no_run"], ""]


def test_the_log_shows_one_item_s_rows_from_its_card_and_one_group_and_its_button_shows_it_unfiltered(
    tmp_path: Path,
) -> None:
    other = row("card written")
    item, by_item, by_button, errors, results = probe(
        tmp_path,
        f"[(click('cl',{{log:'call-1'}}),el('li').value), {log_rows()}, (click('stl',{{go:'log'}}),[el('li').value,"
        f"{log_rows()}]), (type('lg','errors'),{log_rows()}), (type('lg','results'),{log_rows()})]",
        rows=[ROW, other],
    )
    assert (item, by_item, by_button, errors, results) == ("call-1", 1, ["", 2], 1, 1)


def test_the_item_filter_offers_the_item_with_its_rows_counted_and_set_to_all_shows_every_row(tmp_path: Path) -> None:
    offered, off, shown, unset = probe(
        tmp_path,
        f"[(click('cl',{{log:'call-1'}}),options('li')), el('li').disabled, (type('li',''),{log_rows()}), "
        "[options('li'), el('li').disabled]]",
        rows=[ROW, row("card written")],
    )
    assert (offered, off) == ([["", "All"], ["call-1", "call-1 (1)"]], False)
    assert (shown, unset) == (2, [[["", "All"]], True])


def test_each_clear_button_clears_its_own_view_s_filters_and_search_and_the_log_s_item(tmp_path: Path) -> None:
    calls, reports, log = probe(
        tmp_path,
        f"[(type('ct','Tender'),type('cq','call-3'),type('rt','Evaluation'),press('cx'),"
        f"[el('ct').value,el('cq').value,{cards('cl')},el('rt').value,{cards('rl')}]),"
        f"(type('rq','x'),press('rx'),[el('rt').value,el('rq').value,{cards('rl')}]),"
        f"(click('cl',{{log:'call-1'}}),type('lg','errors'),type('lq','x'),press('lx'),"
        f"[el('lg').value,el('lq').value,el('li').value,{log_rows()}])]",
        rows=[ROW, row("card written")],
    )
    # Clearing the calls leaves the reports' filter set.
    assert calls == ["", "", 5, "Evaluation", 1]
    assert reports == ["", "", 5]
    assert log == ["", "", "", 2]


def test_the_script_counts_as_the_run_s_own_counts_are_written(tmp_path: Path) -> None:
    # The one wording rule the script keeps, since a count of days depends on the reader's day.
    shown = probe(tmp_path, "[0,1,2,21].map(n=>count(n,W.day,W.days))")
    assert shown == [counted(number, WORDS["day"], WORDS["days"]) for number in (0, 1, 2, 21)]


@pytest.mark.parametrize(
    ("field", "words"),
    [
        ("text", "searched title"),
        ("href", "e.org/address"),
        ("identifier", "call-1"),
        ("reason", "searched reason"),
    ],
)
def test_the_log_search_searches_the_fields_the_block_names(tmp_path: Path, field: str, words: str) -> None:
    searched, found, missed = probe(
        tmp_path,
        f"(type('lq',{words!r}),[D.log_searched,el('ll').innerHTML.includes('class=\"lr'),"
        "(type('lq','not in any row'),el('ll').innerHTML.includes('class=\"lr'))])",
    )
    assert field in searched
    assert (found, missed) == (True, False)


def test_a_card_shows_its_heading_its_brief_facts_by_their_places_and_its_first_topics(tmp_path: Path) -> None:
    call, report = probe(tmp_path, "[callCard(C[0]), reportCard(R[0])]")
    assert call.count('<span class="xt">') == len(TOPICS) - LIMITS["topics"]
    assert "<dt>Funder</dt>" in call
    assert "<dt>Budget</dt>" in call
    # A call is headed by its summary and a report by its title.
    assert f'<p class="head">{CALL.summary.value}</p>' in call
    assert f"<h3>{CALL.title}</h3>" in call
    assert f'<p class="head">{REPORT.title}</p>' in report
    assert f"<dt>{NAMES['organisation'].capitalize()}</dt>" in report


def test_a_card_shows_a_fact_s_warning_and_a_link_only_where_the_block_gives_an_address(tmp_path: Path) -> None:
    unfound = CALL.summary.model_copy(update={"found": False})
    calls = [a_call(1, 5), a_call(2, 6, summary=unfound, link="not an address")]
    block = data_of(built(calls, [], []))
    [warning] = [fact["warning"] for fact in block["calls"][1]["facts"] if fact["label"] == "Summary"]
    linked, plain = probe(tmp_path, "C.map(callCard)", calls=calls, reports=[])
    assert (f'<div class="warn">{warning}</div>' in linked, f'<div class="warn">{warning}</div>' in plain) == (
        False,
        True,
    )
    # The call's own page and its card are linked; a call whose address is no web address links its card alone.
    assert (linked.count("<a href="), plain.count("<a href=")) == (2, 1)
    assert "Open the call ↗" in plain


def test_a_log_row_with_no_web_address_shows_its_text_unlinked_and_one_with_no_code_its_time_alone(
    tmp_path: Path,
) -> None:
    bare = row("failed", title="A bare title", link="not an address")
    bare["identifier"] = ""
    [drawn] = probe(tmp_path, "D.runs.map(run=>runCard(run))", rows=[bare])
    assert '<div class="txt">A bare title</div>' in drawn
    assert '<div class="rd">8 December 2026, 06:00 UTC</div>' in drawn


def test_what_the_block_gives_is_drawn_as_text_never_as_markup_and_nothing_for_a_missing_value(tmp_path: Path) -> None:
    assert probe(tmp_path, "[esc(null), esc('<a b=\"c\">&')]") == ["", "&lt;a b=&quot;c&quot;&gt;&amp;"]


def test_a_word_is_given_only_its_own_meaning_never_one_every_object_has(tmp_path: Path) -> None:
    meanings = probe(tmp_path, "['constructor','toString','open'].map(meant)")
    assert meanings[:2] == ["", ""]
    assert meanings[2]


# The page's own words the script writes as an element's text, by the element's id.
OWN_TEXTS = {
    "csl": "status",
    "ctl": "type",
    "cpl": "topic",
    "cfl": "funder",
    "cdl": "deadline",
    "cbl": "budget",
    "rtl": "type",
    "rol": "organisation",
    "rpl": "topic",
    "ryl": "year_published",
    "rfl": "format",
    "lgl": "show",
    "lil": "item",
    "gx": "close",
    "cx": "clear_filters",
    "rx": "clear_filters",
    "lx": "clear_filters",
    "pj": "project",
    "pji": "initiative",
}
# And those it writes as an attribute, by the element's id and the attribute.
OWN_ATTRIBUTES = {
    ("hbtn", "aria-label"): "help",
    ("sbtn", "aria-label"): "search_all",
    ("gq", "placeholder"): "search_all",
    ("cq", "placeholder"): "search_calls",
    ("cq", "aria-label"): "search_calls_label",
    ("rq", "placeholder"): "search_reports",
    ("rq", "aria-label"): "search_reports_label",
    ("lq", "placeholder"): "search_log",
}


def test_the_help_panel_shows_every_section_in_order_and_the_page_its_own_words(tmp_path: Path) -> None:
    texts = ",".join(f"el({place!r}).textContent" for place in OWN_TEXTS)
    attributes = ",".join(f"el({place!r}).getAttribute({name!r})" for place, name in OWN_ATTRIBUTES)
    panel, title, written = probe(tmp_path, f"[el('hb').innerHTML, document.title, [{texts},{attributes}]]")
    # Each section's own heading, so a section's name inside another's text does not count for it.
    assert re.findall(r"<h3>([^<]*)</h3>", panel) == [section["name"] for section in help_panel(LISTED)["sections"]]
    assert title == WORDS["name"]
    assert written == [WORDS[word] for word in (*OWN_TEXTS.values(), *OWN_ATTRIBUTES.values())]
