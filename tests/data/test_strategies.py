"""The strategies' reader: one stored strategy into its record, and the strategies a held document names."""

import datetime as dt
import re
from pathlib import Path
from typing import get_args

import pytest

from field_monitoring_pipeline.data import reading, strategies
from field_monitoring_pipeline.data.models import Period, Quoted, Strategy, StrategyType, Topic
from field_monitoring_pipeline.data.reading import Refused, Usable
from field_monitoring_pipeline.data.record import read_card, record_text
from field_monitoring_pipeline.data.reports import subject
from field_monitoring_pipeline.data.store import (
    Downloaded,
    Saved,
    found_item,
)
from field_monitoring_pipeline.data.strategies import (
    ALONE,
    HELD,
    HELD_QUOTED,
    INSTRUCTIONS,
    NAMES,
    QUOTED,
    prepare,
    prepare_held,
)
from tests.samples import STRATEGY, pdf

LINK = "https://example.org/strategy.pdf"
TODAY = dt.date(2026, 11, 28)
TITLE = "Example Trust Strategy 2025-2029"
ITEM = Saved("example", LINK, TITLE, LINK, TODAY)
IS = "The Example Trust is a private foundation."
YEARS = "This strategy guides our work from 2025 to 2029."
GOAL = "Our goal is to make government more responsive."
FUND = "We will fund budget transparency and independent media."
FILE = Downloaded("pdf", pdf(IS, YEARS, GOAL, FUND), None)
TOPICS = (Topic(name="transparency", mark="primary"),)
REST = "--area-not-stated --audience-not-stated --approach-not-stated --partners-not-stated --changes-not-stated"
PERIOD = f'--period-start "2025" --period-end "2029" --period-quote "{YEARS}"'
ANSWER = (
    f'fieldbook --type "thematic" --organisation "Example Trust" --organisation-quote "{IS}" {PERIOD} '
    f'--aims "a responsive government" --aims-quote "{GOAL}" '
    f'--work "budget transparency and independent media" --work-quote "{FUND}" {REST}'
)
EMPTY = [
    f"{label}: empty, because the model marked it not stated"
    for label in ("where", "for whom", "how", "with whom", "what changed since the last one")
]


def use(reply: str) -> Usable[Strategy] | Refused:
    return prepare(ITEM, FILE, TOPICS).use(reply)


def test_the_topic_check_reads_a_strategy_s_title_as_its_head_and_its_text_as_its_body() -> None:
    # A strategy is checked as a report is, by the reports' own function.
    read = subject(ITEM, FILE)
    assert (read.head, read.parts.head, read.parts.body) == ((TITLE,), "title or labels", "text")
    assert FUND in read.body


def test_a_strategy_s_text_is_its_title_then_its_own_words() -> None:
    reading = prepare(ITEM, FILE, TOPICS)
    assert reading.text.startswith(f"Title: {TITLE}\n{IS}")
    assert reading.instructions == "strategies-v1"


def test_an_answer_whose_every_sentence_is_found_becomes_a_strategy() -> None:
    answer = use(ANSWER)
    assert isinstance(answer, Usable)
    made = answer.record
    assert (made.title, made.type, made.link, made.identifier, made.topics) == (TITLE, "thematic", LINK, LINK, TOPICS)
    assert made.period == Period(start=2025, end=2029, quote=YEARS, found=True)
    assert made.organisation is not None
    assert made.aims is not None
    assert (made.organisation.value, made.aims.found, made.partners) == ("Example Trust", True, None)
    assert (answer.notes, answer.misses) == (EMPTY, [])


@pytest.mark.parametrize("kind", get_args(StrategyType.__value__))
def test_each_strategy_type_is_read_from_an_answer(kind: StrategyType) -> None:
    answer = use(ANSWER.replace('--type "thematic"', f'--type "{kind}"'))
    assert isinstance(answer, Usable)
    assert answer.record.type == kind


def test_a_period_marked_not_stated_is_empty_with_its_note() -> None:
    answer = use(ANSWER.replace(PERIOD, "--period-not-stated"))
    assert isinstance(answer, Usable)
    assert answer.record.period is None
    assert answer.notes == ["period: empty, because the model marked it not stated", *EMPTY]


def test_a_period_the_answer_does_not_mention_is_noted_so() -> None:
    answer = use(ANSWER.replace(PERIOD, ""))
    assert isinstance(answer, Usable)
    assert answer.notes == ["period: empty, because the model's answer did not mention it", *EMPTY]


def test_a_period_s_sentence_not_in_the_strategy_is_marked_and_asked_for_again() -> None:
    invented = "The strategy runs from 2025 to 2029."
    answer = use(ANSWER.replace(YEARS, invented))
    assert isinstance(answer, Usable)
    assert answer.record.period == Period(start=2025, end=2029, quote=invented, found=False)
    assert answer.notes == [f"period: this sentence was not found in the strategy: {invented}", *EMPTY]
    assert answer.misses == ["--period-quote: the sentence must be in the text word for word"]


@pytest.mark.parametrize(
    ("year", "label", "kept"),
    [
        pytest.param('--period-start "2025" ', "first", {"start": None, "end": 2029}, id="no first year"),
        pytest.param('--period-end "2029" ', "last", {"start": 2025, "end": None}, id="no last year"),
    ],
)
@pytest.mark.parametrize(
    ("instead", "why"),
    [
        pytest.param("--period-{}-not-stated ", "the model marked it not stated", id="marked not stated"),
        pytest.param("", "the model's answer did not mention it", id="not mentioned"),
    ],
)
def test_a_period_with_one_year_keeps_it_and_notes_the_other_as_empty(
    year: str, label: str, kept: dict[str, int | None], instead: str, why: str
) -> None:
    flag = instead.format("start" if label == "first" else "end")
    answer = use(ANSWER.replace(year, flag))
    assert isinstance(answer, Usable)
    assert answer.record.period == Period(**kept, quote=YEARS, found=True)
    assert answer.notes == [*EMPTY, f"the period's {label} year: empty, because {why}"]


@pytest.mark.parametrize(
    ("reply", "problem"),
    [
        pytest.param(
            ANSWER.replace('"2025"', '"2025-2029"'), "period.start: Input should be a valid integer", id="not a year"
        ),
        pytest.param(
            ANSWER.replace('"2029"', '"29"'),
            "period.end: Input should be greater than or equal to 1000",
            id="a year of two digits",
        ),
        pytest.param(ANSWER.replace('"thematic"', '"annual"'), "type: Input should be", id="a type not of the four"),
        pytest.param(ANSWER.replace('--type "thematic" ', ""), "type: Input should be", id="no type"),
        pytest.param(ANSWER + " --published", "--published is not a flag the instructions offer", id="another flag"),
    ],
)
def test_an_answer_that_cannot_be_used_is_refused_with_its_problem(reply: str, problem: str) -> None:
    answer = use(reply)
    assert isinstance(answer, Refused)
    assert any(each.startswith(problem) for each in answer.problems), answer.problems


def test_a_file_that_cannot_be_read_fails_the_strategy_before_any_request() -> None:
    with pytest.raises(ValueError, match="no text: a scanned PDF"):
        prepare(ITEM, Downloaded("pdf", pdf(), None), TOPICS)


DOCUMENT = f"The trust announced a new plan. {IS} {YEARS} {GOAL}"
CALL = "https://example.org/call"
# The call's link is not its identifier, as for a page named by its address and the code of its words.
SAVED_CALL = Saved("eiti", f"{CALL}#as-saved", "A call", CALL, TODAY)
# The first strategy found in a held call, named as the run names it.
FIRST = found_item(SAVED_CALL, "strategies", 1, "Example Trust strategy", TODAY)
FOUND = (
    f'fieldbook --title "Example Trust strategy" --type "institutional" --organisation "Example Trust" '
    f'--organisation-quote "{IS}" {PERIOD} --aims "a responsive government" --aims-quote "{GOAL}" '
    f"--work-not-stated {REST}"
)


def test_a_strategy_found_in_a_held_document_is_checked_on_its_title_and_its_quoted_sentences() -> None:
    answer = prepare_held(DOCUMENT, ()).use(f"{FOUND}\n")
    assert isinstance(answer, Usable)
    [found] = answer.record
    assert (found.order, found.subject.title, found.subject.parts.body) == (
        1,
        "Example Trust strategy",
        "quoted sentences",
    )
    assert found.subject.body == f"{IS} {YEARS} {GOAL}"
    made = found.record(FIRST, TOPICS)
    assert (made.title, made.type, made.instructions, made.identifier, made.link) == (
        "Example Trust strategy",
        "institutional",
        HELD,
        FIRST.identifier,
        CALL,
    )
    assert made.period == Period(start=2025, end=2029, quote=YEARS, found=True)
    assert found.notes == ["what it will work on: empty, because the model marked it not stated", *EMPTY]


def test_a_held_line_with_no_title_or_a_year_that_is_no_year_cannot_be_read_and_the_other_line_stands() -> None:
    untitled = FOUND.replace('--title "Example Trust strategy" ', "")
    answer = prepare_held(DOCUMENT, ()).use(f"{untitled}\n{FOUND}\n{FOUND.replace('"2025"', '"soon"')}")
    assert isinstance(answer, Usable)
    assert [found.order for found in answer.record] == [2]
    assert answer.unread[0] == "line 1: --title must give the strategy's title"
    assert answer.unread[1].startswith("line 3: period.start: Input should be a valid integer")


def test_a_held_line_with_one_year_and_a_sentence_not_in_the_document_keeps_both_and_asks_again() -> None:
    invented = "The plan runs to 2029."
    line = FOUND.replace('--period-start "2025"', "--period-start-not-stated").replace(YEARS, invented)
    answer = prepare_held(DOCUMENT, ()).use(f"{line}\n")
    assert isinstance(answer, Usable)
    [found] = answer.record
    assert found.record(FIRST, TOPICS).period == Period(start=None, end=2029, quote=invented, found=False)
    assert found.notes == [
        f"period: this sentence was not found in the document it was found in: {invented}",
        "what it will work on: empty, because the model marked it not stated",
        *EMPTY,
        "the period's first year: empty, because the model marked it not stated",
    ]
    assert answer.misses == ["line 1: --period-quote: the sentence must be in the text word for word"]


@pytest.mark.parametrize(
    ("line", "problem"),
    [
        pytest.param(
            FOUND.replace('"institutional"', '"annual"'), "line 1: type: Input should be", id="a type not of the four"
        ),
        pytest.param(
            FOUND.replace(f' --period-quote "{YEARS}"', ""),
            "line 1: period.quote: Input should be",
            id="years with no sentence",
        ),
    ],
)
def test_a_held_line_s_problem_names_its_field(line: str, problem: str) -> None:
    answer = prepare_held(DOCUMENT, ()).use(f"{line}\n")
    assert isinstance(answer, Refused)
    assert any(each.startswith(problem) for each in answer.problems), answer.problems


def test_the_one_line_none_means_the_document_names_no_strategy() -> None:
    answer = prepare_held(DOCUMENT, ()).use("fieldbook --none")
    assert isinstance(answer, Usable)
    assert answer.record == []


@pytest.mark.parametrize(
    ("name", "offered"),
    [
        pytest.param(INSTRUCTIONS, QUOTED | ALONE, id="a strategy's own text"),
        pytest.param(HELD, HELD_QUOTED | ALONE | {"none"}, id="a document already held"),
    ],
)
def test_the_strategy_instructions_write_only_flags_the_code_offers_and_their_example_builds(
    name: str, offered: frozenset[str]
) -> None:
    text = (Path(reading.__file__).parent / "instructions" / f"{name}.md").read_text(encoding="utf-8")
    assert f"`{reading.BEGIN}`" in text
    assert f"`{reading.END}`" in text
    # Every flag the text writes, in its prose and in its example line, is one the code offers, and each fact's own
    # "not stated" flag is written.
    written = set(re.findall(r"--([a-z][a-z-]*)", text))
    assert ALONE <= written <= offered
    # The fields table names the facts the code reads, the period as its two years, and its list of types is the
    # type's own members.
    fields = set(re.findall(r"^\| ([a-z-]+) \|", text, re.MULTILINE))
    years = {f"{strategies.PERIOD}-{year}" for year in strategies.YEARS}
    facts = set(strategies.NAMES) - {strategies.PERIOD}
    assert fields == {*facts, *years, "type", *(["title"] if name == HELD else [])}
    [types] = re.findall(r"\| One of: (.+?) \|", text)
    assert set(re.findall(r'"([^"]+)"', types)) == set(get_args(StrategyType.__value__))
    [example] = [line for line in text.splitlines() if line.startswith("fieldbook ")]
    prepared = prepare(ITEM, FILE, TOPICS) if name == INSTRUCTIONS else prepare_held("Any text.", ())
    assert isinstance(prepared.use(example), Usable)


def test_a_strategy_s_facts_are_one_list_its_reading_and_its_record_share() -> None:
    # Every named fact but the period is a value with its sentence; the record adds the type and what our code gives.
    quoted = {name for name, field in Strategy.model_fields.items() if field.annotation == Quoted | None}
    assert (set(strategies.FACTS), set(strategies.NAMES) - quoted) == (quoted, {strategies.PERIOD})
    ours = {"title", "topics", "link", "identifier", "model", "instructions"}
    assert set(Strategy.model_fields) == {*strategies.NAMES, "type"} | ours


NO_FACTS = STRATEGY.model_copy(update=dict.fromkeys(NAMES))
WHOLE = STRATEGY.model_copy(
    update={"partners": Quoted(value="local groups", quote="We work with local groups.", found=True)}
)
MISSED = WHOLE.model_copy(update={name: getattr(WHOLE, name).model_copy(update={"found": False}) for name in NAMES})
assert STRATEGY.period is not None
NO_START = STRATEGY.model_copy(update={"period": STRATEGY.period.model_copy(update={"start": None})})
NO_END = STRATEGY.model_copy(update={"period": STRATEGY.period.model_copy(update={"end": None})})
RECORDS = [
    pytest.param(STRATEGY, id="as read"),
    pytest.param(NO_FACTS, id="empty fields"),
    pytest.param(MISSED, id="sentences not found"),
    pytest.param(NO_START, id="no first year"),
    pytest.param(NO_END, id="no last year"),
    pytest.param(STRATEGY.model_copy(update={"title": "Strat\u00e9gie 2030 \u2019"}), id="a title not in ASCII"),
]


@pytest.mark.parametrize("strategy", RECORDS)
def test_each_strategy_s_record_survives_the_round_trip_in_plain_ascii_with_nothing_below_it(
    strategy: Strategy,
) -> None:
    text = record_text(strategy)
    assert text.isascii()
    assert text.endswith("\n---\n")
    assert read_card("strategies", text) == strategy


def test_a_strategy_s_record_writes_its_fields_in_the_order_the_type_declares_them() -> None:
    # The order the values were given in does not reach the file: the bytes follow the type alone.
    again = Strategy.model_validate(dict(reversed(STRATEGY.model_dump().items())))
    text = record_text(again)
    names = [line.partition(":")[0] for line in text.split("\n")[1:-2] if not line.startswith("  ")]
    assert names == list(Strategy.model_fields)
    assert text == record_text(STRATEGY)
