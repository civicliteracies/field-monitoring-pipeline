from typing import get_args

import pytest

from field_monitoring_pipeline.data.models import CallType, ReportType
from field_monitoring_pipeline.data.reports import NAMES
from field_monitoring_pipeline.data.settings import TopicList
from field_monitoring_pipeline.data.tags import NEAR, NEAR_IN_WORDS
from field_monitoring_pipeline.presentation.groups import GROUP_ENTRIES, SAVED
from field_monitoring_pipeline.presentation.page_help import (
    CALL_FACT_MEANINGS,
    FORMAT,
    REPORT_FACT_MEANINGS,
    STATUS_MEANINGS,
    TITLE_ONLY,
    days_meaning,
    days_sample,
    help_panel,
    meanings,
    merged,
    topic_meaning,
    topic_meanings,
)


def about(key: str) -> str:
    # A listed topic's meaning, as the page finds it by the words the topic is shown by.
    return topic_meanings(LISTED)[LISTED.topics[key].shown]


from field_monitoring_pipeline.presentation.page_words import (
    COLOURS,
    SOON,
    STATES,
    TYPE_NAMES,
    WORDS,
    Style,
)
from field_monitoring_pipeline.presentation.write import CALL_LABELS, label
from tests.presentation.block import LISTED
from tests.presentation.test_dashboard import HELD_STATUSES, HELD_WORDS, SHOWN_FORMATS, STATUSES

HELP = help_panel(LISTED)


def lines(section: str, part: str | None = None) -> list[str]:
    [found] = [each for each in HELP["sections"] if each["name"] == section]
    return [line["word"] for each in found["parts"] if part in (None, each["name"]) for line in each["lines"]]


def test_every_type_and_every_style_has_its_name() -> None:
    assert set(TYPE_NAMES) == {*get_args(CallType.__value__), *get_args(ReportType.__value__)}
    assert set(COLOURS) == set(get_args(Style.__value__))


def test_the_title_only_words_are_weak_words() -> None:
    assert set(TITLE_ONLY) <= set(LISTED.weak_words)


def test_every_word_a_reader_can_point_at_has_its_meaning() -> None:
    meant = meanings()
    assert STATUSES <= set(meant)
    assert {state["name"].lower() for state in STATES} <= set(meant)
    assert set(topic_meanings(LISTED)) == {entry.shown for entry in LISTED.topics.values()}
    assert all(topic_meanings(LISTED).values())
    assert meant["read for reports"].endswith(" From the reports run.")


def test_a_topic_never_matched_by_its_name_alone_is_not_said_to_be() -> None:
    assert '"governance"' not in about("governance")
    assert '"transparency", "beneficial ownership"' in about("transparency")
    assert "within ten words" in about("transparency")


def test_a_topic_whose_phrases_all_count_only_in_a_title_is_given_no_rule_for_the_text() -> None:
    title_only = tuple(phrase.text for phrase in LISTED.phrases() if phrase.topic == "transparency")
    listed = LISTED.model_copy(update={"weak_words": (*LISTED.weak_words, *title_only)})
    assert "within" not in topic_meaning("transparency", listed)


def test_the_help_s_sentences_read_as_written() -> None:
    assert about("transparency") == (
        'Given when the source names it, when a title has a phrase such as "transparency", "beneficial ownership", '
        '"open budget", "freedom of information", or when the text has one of its phrases within ten words of a '
        "different phrase of the topic list, neither of them a word that counts only in a title."
    )
    [topics] = [each for each in HELP["sections"] if each["name"] == "Topics"]
    assert topics["parts"][0]["before"] == (
        "What a call or report is about, from the topic list of CLI. Some words count only in a title, such as "
        '"accountability", "public procurement". A title that names another sector, such as "police", gives no topic '
        'unless it has a phrase of the list. A phrase inside a name such as "democratic republic" does not count.'
    )
    assert (days_meaning(), HELP["days"]) == ("Days until the deadline. Red: 7 or fewer. Amber: 30 or fewer.",) * 2
    assert [meanings()[state["name"].lower()] for state in STATES][1] == "Announced, and not open yet."
    assert [STATUS_MEANINGS[word] for word in ("nothing new", "no date stated", "no format stated")] == [
        (
            "Checked. The source listed nothing new. A report that one of its projects links has its own row, as a "
            "download or a reading that failed does."
        ),
        "No date is given that shows it is current, so it gets no card or record. The row says why.",
        "The report's format cannot be told from the copy its text was read from. The row says why.",
    ]
    assert (WORDS["today"], WORDS["ago"]) == ("today", "{} ago")
    lines = {
        (section["name"], line["word"]): line["meaning"]
        for section in HELP["sections"]
        for part in section["parts"]
        for line in part["lines"]
    }
    assert lines["Reports", "Not stated"] == "The report does not say."
    # The format is a tag with no label, so the help says it after the report's marks.
    [reports] = [section for section in HELP["sections"] if section["name"] == "Reports"]
    assert (
        reports["parts"][0]["after"]
        == FORMAT
        == (
            "The tag after a report's type is its format: the kind of copy its text was read from, a web page, a PDF, a "
            "Word file, a spreadsheet, a packed file, or the source's record of a call. A report found in a call has the "
            "call's. When the format cannot be told from that copy, no tag is shown, the Format filter offers "
            '"Not stated" for it, and the log says why.'
        )
    )
    assert [(entry["name"], entry["one"], entry["many"]) for entry in GROUP_ENTRIES] == [
        ("Errors", "error", "errors"),
        ("Results", "result", "results"),
        ("Set aside", "set aside", "set aside"),
        ("Other", "other", "other"),
    ]


def test_the_format_help_names_every_format_a_report_can_show() -> None:
    names = set(SHOWN_FORMATS.values())
    assert [name for name in sorted(names) if name.lower() not in FORMAT.lower()] == []


def test_the_distance_the_topic_check_reads_is_written_once_as_a_word() -> None:
    assert (NEAR, NEAR_IN_WORDS) == (10, "ten")


def test_the_help_s_sample_of_days_falls_in_the_last_window_alone_and_the_windows_rise() -> None:
    limits = [days for days, _ in SOON]
    assert limits == sorted(limits)
    assert [days_sample() <= limit for limit in limits] == [False] * (len(limits) - 1) + [True]


def test_two_meanings_for_one_word_stop_the_build_with_the_word_named() -> None:
    assert merged({"open": "a"}, {"new": "b"}) == {"open": "a", "new": "b"}
    with pytest.raises(ValueError, match="^the dashboard gives two meanings to: open$"):
        merged({"open": "a"}, {"open": "b"})


def test_two_topics_shown_by_the_same_words_in_any_letters_stop_the_build() -> None:
    topics = {**LISTED.topics, "governance": LISTED.topics["governance"].model_copy(update={"shown": "TRANSPARENCY"})}
    with pytest.raises(ValueError, match="^the dashboard gives two meanings to: transparency$"):
        topic_meanings(LISTED.model_copy(update={"topics": topics}))


def test_a_topic_shown_as_another_word_of_the_page_keeps_its_own_meaning_and_the_word_its_own() -> None:
    # A topic's meaning is found by the topic's own words, so it shares no table with a type, a state or a status.
    topics = {**LISTED.topics, "governance": LISTED.topics["governance"].model_copy(update={"shown": "Open"})}
    assert topic_meanings(LISTED.model_copy(update={"topics": topics}))["Open"] == about("governance")
    assert meanings()["open"] != about("governance")
    # A type with no meaning is still not a word a reader can point at.
    assert "grant" not in meanings()


def test_the_help_s_sample_of_a_filter_s_choice_is_in_the_form_the_page_draws_choices_in(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def before() -> str | None:
        [filters] = [each for each in help_panel(LISTED)["sections"] if each["name"] == "Filters"]
        return filters["parts"][0]["before"]

    ending = f' Filters work with the search. "{WORDS["clear_filters"]}" resets them.'
    assert before() == f'Each choice shows its count, such as "Open (4)".{ending}'
    monkeypatch.setitem(WORDS, "choice", "{}: {}")
    assert before() == f'Each choice shows its count, such as "Open: 4".{ending}'


def test_the_help_names_a_topic_s_name_as_a_phrase_exactly_when_the_topic_list_matches_it_as_one() -> None:
    class Renaming(TopicList):
        # A topic list that matches every topic by its name and by one phrase more.
        def named(self, name: str) -> tuple[str, ...]:
            return (name, f"the-{name}")

    listed = Renaming.model_validate(LISTED.model_dump())
    assert '"transparency", "the transparency", "beneficial ownership"' in topic_meaning("transparency", listed)
    assert "the-transparency" in [phrase.text for phrase in listed.phrases()]


def test_a_topic_s_note_leads_its_meaning() -> None:
    note = LISTED.topics["extractives-eiti"].note
    assert note == "EITI is the Extractive Industries Transparency Initiative."
    assert about("extractives-eiti").startswith(f"{note} Given when the source names it")


def test_a_rule_the_topic_list_gives_no_word_for_is_not_said_in_the_topics_part() -> None:
    listed = LISTED.model_copy(update={"other_sectors": (), "cancelling_names": ()})
    [topics] = [each for each in help_panel(listed)["sections"] if each["name"] == "Topics"]
    assert topics["parts"][0]["before"] == (
        "What a call or report is about, from the topic list of CLI. Some words count only in a title, such as "
        '"accountability", "public procurement".'
    )


def test_the_help_names_each_colour_each_state_and_each_fact_label_the_page_shows() -> None:
    assert lines("Colours") == [*COLOURS.values(), "Plain"]
    assert lines("Calls")[: len(STATES)] == [state["name"] for state in STATES]
    assert lines("Calls", "On a call card") == [*(CALL_LABELS[name] for name in CALL_FACT_MEANINGS), "Not stated"]
    labels = [label(NAMES[name]) for name in REPORT_FACT_MEANINGS]
    assert lines("Reports", "On a report card") == ["Published", *labels, "Not stated"]
    assert set(CALL_FACT_MEANINGS) == set(CALL_LABELS)
    assert set(REPORT_FACT_MEANINGS) == set(NAMES)


def test_the_log_part_of_the_help_lists_every_word_a_row_is_written_with_once() -> None:
    shown = [word.lower() for word in lines("Log")]
    assert len(shown) == len(set(shown))
    # A held document's status is listed by its word, and every kind's saved word as the one word "saved".
    alone = {"saved" if status in SAVED else status for status in STATUSES - HELD_STATUSES}
    assert set(shown) == HELD_WORDS | alone
