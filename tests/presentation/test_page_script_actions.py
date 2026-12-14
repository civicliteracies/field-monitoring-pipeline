"""The page's script, run on a fixed day: what a click, a key, the pointer and the focus do."""

from pathlib import Path

import pytest

from field_monitoring_pipeline.presentation.page_words import LIMITS, VIEWS, WORDS
from tests.presentation.page_samples import REPORTS, ROW, cards, log_rows, probe
from tests.presentation.test_dashboard import row


def test_a_dotted_word_shows_its_meaning_until_escape_is_pressed(tmp_path: Path) -> None:
    shown, hidden = probe(
        tmp_path,
        "[(hit(node('span',{def:'A meaning'})),[el('tip').hidden,el('tip').textContent]),(key('Escape'),el('tip').hidden)]",
    )
    assert (shown, hidden) == ([False, "A meaning"], True)


def test_a_dotted_word_tapped_again_or_scrolled_away_hides_its_meaning_and_another_s_replaces_it(
    tmp_path: Path,
) -> None:
    states = probe(
        tmp_path,
        "(a=node('span',{def:'A'}),b=node('span',{def:'B'}),[(hit(a),el('tip').hidden),(hit(a),el('tip').hidden),"
        "(hit(a),hit(b),[el('tip').hidden,el('tip').textContent]),(listeners.scroll(),el('tip').hidden),"
        "(hit(b),el('tip').hidden)])",
    )
    # After a scroll the same word's tap shows its meaning again: the scroll forgot the word.
    assert states == [False, True, [False, "B"], True, False]


def test_a_meaning_sits_under_its_word_or_above_it_at_the_foot_of_the_screen_and_inside_its_sides(
    tmp_path: Path,
) -> None:
    places = probe(
        tmp_path,
        "(el('tip').offsetHeight=20,el('tip').offsetWidth=280,[{top:100,bottom:120,left:2},{top:770,bottom:790,left:1100}]"
        ".map(rect=>(hit(node('span',{def:'A'},null,{rect})),[el('tip').style.top,el('tip').style.left])))",
    )
    assert places == [["126px", "8px"], ["744px", "912px"]]


def test_a_dotted_word_shows_its_meaning_under_a_pointer_that_hovers_and_by_enter_and_loses_it_with_the_focus(
    tmp_path: Path,
) -> None:
    word = "(w=node('span',{def:'A'}),inner=node('b',{},w),other=node('span',{}),"
    still, over, inside, left, entered, blurred, plain = probe(
        tmp_path,
        word + "[(over(inner),el('tip').hidden),(hover=true,over(inner),el('tip').hidden),"
        "(out(inner,w),el('tip').hidden),(out(inner,other),el('tip').hidden),"
        "(key('Enter',w),el('tip').hidden),(blur(w),el('tip').hidden),"
        "(key('Enter',w),key('Enter',other),over(other),out(other,w),blur(other),el('tip').hidden)])",
    )
    # A pointer that cannot hover shows nothing; one that can shows the meaning from any part of the word, keeps it
    # while it moves inside the word, and loses it on leaving.
    assert (still, over, inside, left) == (True, False, False, True)
    # Enter shows it and the focus leaving hides it; an element with no meaning does neither.
    assert (entered, blurred, plain) == (False, True, False)


def test_the_help_opens_from_its_button_and_shuts_by_its_own_button_or_escape(tmp_path: Path) -> None:
    states = probe(
        tmp_path,
        "[el('help').hidden,(press('hbtn'),el('help').hidden),(press('hx'),el('help').hidden),"
        "(press('hbtn'),key('Escape'),el('help').hidden),(press('hbtn'),press('help'),el('help').hidden)]",
    )
    assert states == [True, False, True, True, True]


def test_the_help_takes_the_focus_hides_a_meaning_and_gives_the_focus_back_when_it_shuts(tmp_path: Path) -> None:
    opened, shut = probe(
        tmp_path,
        "(el('sbtn').focus(),hit(node('span',{def:'A'})),[(press('hbtn'),[document.activeElement.id,el('tip').hidden]),"
        "(press('hx'),document.activeElement.id)])",
    )
    assert (opened, shut) == (["hx", True], "sbtn")


def test_the_search_opens_finds_the_cards_of_its_words_and_shuts(tmp_path: Path) -> None:
    opened, found, shut = probe(
        tmp_path,
        f"[(press('sbtn'),[el('gs').hidden,document.activeElement.id]),(type('gq','call-1'),{cards('ov')}),"
        "(press('gx'),[el('gs').hidden,el('gq').value])]",
    )
    assert (opened, found, shut) == ([False, "gq"], 1, [True, ""])


def test_the_search_shuts_by_its_button_by_escape_and_on_leaving_the_overview_and_shows_every_card_again(
    tmp_path: Path,
) -> None:
    opened = f"(press('sbtn'),type('gq','call-1'),{cards('ov')})"
    shut = f"[el('gs').hidden,el('gq').value,{cards('ov')}]"
    states = probe(
        tmp_path,
        f"[{opened},(press('sbtn'),{shut}),{opened},(key('Escape'),{shut}),{opened},"
        f"(click('nav',{{go:'calls'}}),{shut}),el('sbtn').hidden,(click('nav',{{go:'ov'}}),el('sbtn').hidden)]",
    )
    # The overview shows its first cards of each kind when no search is on.
    every = min(LIMITS["cards"], 4) + min(LIMITS["cards"], len(REPORTS))
    assert states == [1, [True, "", every], 1, [True, "", every], 1, [True, "", every], True, False]


def test_escape_shuts_the_help_before_the_search(tmp_path: Path) -> None:
    states = probe(
        tmp_path,
        "(press('sbtn'),press('hbtn'),[(key('Escape'),[el('help').hidden,el('gs').hidden]),"
        "(key('Escape'),[el('help').hidden,el('gs').hidden])])",
    )
    assert states == [[True, False], [True, True]]


def test_going_to_a_view_shows_its_section_alone_its_title_and_its_button_as_the_one_selected(tmp_path: Path) -> None:
    shown, title, selected = probe(
        tmp_path,
        "(click('nav',{go:'reports'}),[D.views.filter(v=>!el(v.key).hidden).map(v=>v.key),el('ttl').textContent,"
        "el('nav').querySelectorAll('button').map(b=>[b.dataset.go,b.attrs['aria-selected']])])",
    )
    [view] = [view for view in VIEWS if view["key"] == "reports"]
    assert (shown, title) == (["reports"], view["title"])
    assert selected == [[each["key"], str(each["key"] == "reports").lower()] for each in VIEWS]


def test_a_tile_goes_to_its_view_with_its_choice_set_and_the_other_filters_cleared(tmp_path: Path) -> None:
    calls, log = probe(
        tmp_path,
        f"[(type('ct','Tender'),click('ov',{{go:'calls',set:'open'}}),[el('cs').value,el('ct').value,{cards('cl')}]),"
        f"(click('cl',{{log:'call-1'}}),click('lt',{{go:'log',set:'results'}}),"
        f"[el('lg').value,el('li').value,{log_rows()}])]",
        rows=[ROW, row("card written")],
    )
    assert (calls, log) == (["open", "", 3], ["results", "", 1])


def test_a_card_opens_and_shuts_when_its_body_is_clicked(tmp_path: Path) -> None:
    states = probe(
        tmp_path,
        "(c=card('See more'),[1,2].map(()=>(hit(c),[c.more.attrs['aria-expanded'],c.shut.textContent])))",
    )
    assert states == [["true", WORDS["see_less"]], ["false", "See more"]]


def test_a_card_opens_by_its_see_more_button_and_by_a_plain_part_of_it_and_not_while_text_is_selected(
    tmp_path: Path,
) -> None:
    states = probe(
        tmp_path,
        "(c=card('See more'),[c.more,c.shut,node('p',{},c),node('p',{},c)].map((part,i)=>(selected=i===3?'words':'',"
        "hit(part),c.more.attrs['aria-expanded'])))",
    )
    assert states == ["true", "false", "true", "true"]


@pytest.mark.parametrize("tag", ["a", "button", "select", "input", "label"])
def test_a_click_on_a_link_or_a_control_inside_a_card_does_not_open_the_card(tmp_path: Path, tag: str) -> None:
    opened, inside = probe(
        tmp_path,
        f"(c=card('See more'),[(hit(node({tag!r},{{}},c)),c.more.attrs['aria-expanded']),"
        f"(hit(node('span',{{}},node({tag!r},{{}},c))),c.more.attrs['aria-expanded'])])",
    )
    assert (opened, inside) == (None, None)


def test_a_card_s_log_rows_button_opens_the_log_at_its_item_and_leaves_the_card_shut(tmp_path: Path) -> None:
    expanded, item, shown = probe(
        tmp_path,
        "(c=card('See more'),click('cl',{log:'call-1'},c),[c.more.attrs['aria-expanded'],el('li').value,"
        "D.views.filter(v=>!el(v.key).hidden).map(v=>v.key)])",
    )
    assert (expanded, item, shown) == (None, "call-1", ["log"])


def test_an_id_the_template_does_not_have_is_not_found_as_in_a_browser(tmp_path: Path) -> None:
    assert probe(tmp_path, "[document.getElementById('nope'),document.getElementById('cn')!==null]") == [None, True]
