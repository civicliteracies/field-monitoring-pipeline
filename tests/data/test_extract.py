import json
import re
from dataclasses import replace
from pathlib import Path
from typing import get_args

import httpx2
import pytest

from field_monitoring_pipeline.data import extract
from field_monitoring_pipeline.data.extract import build, prepare, text
from field_monitoring_pipeline.data.models import Call, CallType, Named, Quoted
from field_monitoring_pipeline.data.reading import Answer, Prepared, read
from field_monitoring_pipeline.data.store import RequestWord
from tests.samples import (
    AGAIN,
    EU,
    EXTRACTIVES,
    FUNDER,
    GIVEN,
    GUIDE,
    LINE,
    REPLY,
    keeping,
    model,
    reading,
    stored,
)

ROOT = Path(__file__).parent.parent.parent
INSTRUCTIONS = (
    ROOT / "src" / "field_monitoring_pipeline" / "data" / "instructions" / f"{extract.INSTRUCTIONS}.md"
).read_text(encoding="utf-8")
CONSUMPTION = "Users’ consumption patterns of news are identified (online and offline)."
# The recorded reply with words dropped from the middle of its summary's sentence.
DROPPED = REPLY.replace("sectors, in particular by addressing", "sectors by addressing")
MISSED = "--summary-quote: the sentence must be in the text word for word"


def test_a_recorded_reply_becomes_a_record_with_every_sentence_found() -> None:
    assert build(stored(), GIVEN, REPLY) == (
        Call.model_validate({
            "title": "Identifying user-focused solutions to support news media freedom",
            "type": "grant",
            "funder": None,
            "opening": {"date": "2027-05-13", "quote": "Opening date: 2027-05-13", "found": True},
            "deadline": {"date": "2027-09-23", "quote": "Deadline: 2027-09-23", "found": True},
            "budget": {
                "value": "12 000 000 € (each winning project: 3 500 000 € to 4 000 000 €)",
                "quote": (
                    "Budget 2027: 12 000 000 € (each winning project: 3 500 000 € to 4 000 000 €); "
                    "winning projects expected: 3"
                ),
                "found": True,
            },
            "summary": {
                "value": (
                    "Grants to support innovation, address data gaps, and test business models that enhance the "
                    "independence and resilience of the news media sector."
                ),
                "quote": (
                    "Applicants are invited to contribute to enhancing innovation across the news media sectors, in "
                    "particular by addressing data gaps, researching inspirational examples of scalable models and "
                    "testing industrial models that can advance financial independence as well as editorial "
                    "independence."
                ),
                "found": True,
            },
            "eligibility": {
                "value": "academia, civil society organisations, and news sector representatives forming consortia",
                "quote": (
                    "Consortia should: bring together academia (including from SSH disciplines), civil society "
                    "organisations and multiple news sectors representatives (including influencers and other "
                    "content creators); where applicable, leverage the data and services available through European "
                    "Research Infrastructures federated under the European Open Science Cloud (EOSC), as well as "
                    "data from relevant Data Spaces;"
                ),
                "found": True,
            },
            "area": {
                "value": "Europe",
                "quote": (
                    "Key data gaps affecting the news media sectors at European level are addressed and all relevant "
                    "stakeholders dispose of an updated and comprehensive knowledge base."
                ),
                "found": True,
            },
            "topics": [
                {"name": "AI-and-civic", "mark": "primary"},
                {"name": "data-journalism", "mark": "secondary"},
            ],
            "link": (
                "https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/opportunities/topic-details/"
                "HORIZON-CL2-2027-01-DEMOCRACY-06"
            ),
            "identifier": "HORIZON-CL2-2027-01-DEMOCRACY-06",
            "model": "gemini-3.5-flash-lite",
            "instructions": extract.INSTRUCTIONS,
        }),
        [FUNDER],
    )


@pytest.mark.parametrize(
    ("line", "reason"),
    [
        (LINE, "the model's answer did not mention it"),
        (LINE + " --area-not-stated --eligibility-not-stated --funder-not-stated", "the model marked it not stated"),
    ],
)
def test_each_empty_box_gets_its_note_in_the_record_s_own_order(line: str, reason: str) -> None:
    _, notes = build(stored(), GIVEN, line)
    assert notes == [f"{name}: empty, because {reason}" for name in ("funder", "who can apply", "where")]


def test_a_call_is_built_with_the_topics_it_is_given_and_makes_none_itself() -> None:
    call, notes = build(stored(), EXTRACTIVES, LINE)
    assert call.topics == EXTRACTIVES
    assert notes == [
        f"{name}: empty, because the model's answer did not mention it" for name in ("funder", "who can apply", "where")
    ]


def test_a_value_with_no_sentence_is_refused() -> None:
    with pytest.raises(ValueError, match="quote"):
        build(stored(), GIVEN, 'fieldbook --type "grant" --summary "Funds news media."')


@pytest.mark.parametrize(
    ("line", "refusal"),
    [
        (LINE + ' --title-quote "A title."', "--title-quote is not a flag the instructions offer"),
        (LINE + ' --type "grant"', "--type is given twice"),
        (f'fieldbook --summary "Funds news media." --summary-quote "{GUIDE}" --type', "Expecting value"),
    ],
)
def test_a_malformed_line_is_refused(line: str, refusal: str) -> None:
    with pytest.raises(ValueError, match=refusal):
        build(stored(), GIVEN, line)


def test_a_sentence_in_the_text_is_found_and_the_model_asked_once() -> None:
    call, notes, asked = reading(REPLY)
    assert len(asked) == 1
    assert call.summary.found
    assert notes == [FUNDER]


def test_a_quote_is_found_whatever_its_line_breaks_and_spaces() -> None:
    quote = GUIDE.replace("information in", "information\\n in").replace("Horizon", " Horizon")
    call, _ = build(
        stored(), GIVEN, f'fieldbook --type "grant" --summary "Funds news media." --summary-quote "{quote}"'
    )
    assert call.summary.quote == "See the information\n in the  Horizon Europe Programme Guide."
    assert call.summary.found


@pytest.mark.parametrize(
    "quote",
    [
        pytest.param(CONSUMPTION.replace("’", "'"), id="straight apostrophe"),
        pytest.param(CONSUMPTION.lower(), id="letter case"),
    ],
)
def test_a_quote_is_found_only_letter_for_letter(quote: str) -> None:
    line = 'fieldbook --type "grant" --summary "Funds news media." --summary-quote "{}"'
    assert build(stored(), GIVEN, line.format(CONSUMPTION))[0].summary.found
    assert not build(stored(), GIVEN, line.format(quote))[0].summary.found


@pytest.mark.parametrize("quote", ["", "  "], ids=["empty", "only spaces"])
def test_a_quote_with_no_words_is_not_found(quote: str) -> None:
    line = f'fieldbook --type "grant" --summary "Funds news media." --summary-quote "{quote}"'
    assert not build(stored(), GIVEN, line)[0].summary.found


def test_a_sentence_with_words_dropped_is_caught_and_asked_about_once_more() -> None:
    call, notes, asked = reading(DROPPED, REPLY)
    first, second = asked
    assert second == [
        *first,
        {"role": "assistant", "content": DROPPED},
        {"role": "user", "content": f"{AGAIN}\n{MISSED}"},
    ]
    assert call == build(stored(), GIVEN, REPLY)[0]
    assert notes == [f"first answer: {MISSED}", FUNDER]


@pytest.mark.parametrize(
    ("words", "changed", "flag"),
    [
        ("inspirational examples", "good examples", "summary"),
        ("multiple news sectors", "many news sectors", "eligibility"),
        ("comprehensive knowledge base", "complete knowledge base", "area"),
    ],
)
def test_the_problem_line_of_a_sentence_not_found_names_its_flag(words: str, changed: str, flag: str) -> None:
    _, _, asked = reading(REPLY.replace(words, changed), REPLY)
    assert asked[1][-1]["content"] == f"{AGAIN}\n--{flag}-quote: the sentence must be in the text word for word"


def test_a_sentence_with_one_figure_changed_is_missed_twice_and_kept_marked() -> None:
    sentence = (
        "The granting authority may, up to 4 years after the end of the action, object to a transfer of ownership"
    )
    assert sentence in text(stored())
    changed = sentence.replace("4 years", "3 years")
    answer = f'fieldbook --type "grant" --funder-not-stated --summary "Funds news media." --summary-quote "{changed}"'
    call, notes, asked = reading(answer, answer)
    assert len(asked) == 2
    assert call.summary == Quoted(value="Funds news media.", quote=changed, found=False)
    assert notes == [
        f"first answer: {MISSED}",
        f"second answer: {MISSED}",
        FUNDER,
        f"summary: this sentence was not found in the call: {changed}",
        "who can apply: empty, because the model's answer did not mention it",
        "where: empty, because the model's answer did not mention it",
    ]


def test_a_usable_second_answer_is_kept_even_when_it_misses_more() -> None:
    first = REPLY.replace("inspirational examples", "good examples").replace(
        "comprehensive knowledge", "complete knowledge"
    )
    second = first.replace("multiple news sectors", "many news sectors")
    call, notes, asked = reading(first, second)
    expected, expected_notes = build(stored(), GIVEN, second)
    rule = "the sentence must be in the text word for word"
    assert asked[1][-1]["content"] == f"{AGAIN}\n--summary-quote: {rule}\n--area-quote: {rule}"
    assert call == expected
    assert notes == [
        *(f"first answer: --{flag}-quote: {rule}" for flag in ("summary", "area")),
        *(f"second answer: --{flag}-quote: {rule}" for flag in ("summary", "eligibility", "area")),
        *expected_notes,
    ]


def test_a_usable_first_answer_is_kept_when_the_second_cannot_be_used() -> None:
    call, notes, _ = reading(DROPPED, "I could not decide.")
    assert call == build(stored(), GIVEN, DROPPED)[0]
    assert not call.summary.found
    assert notes == [
        f"first answer: {MISSED}",
        "second answer: the answer must hold exactly one line beginning with fieldbook; it holds 0",
        FUNDER,
        f"summary: this sentence was not found in the call: {call.summary.quote}",
    ]


def test_a_second_request_that_fails_fails_the_reading_with_the_first_answer_s_problems() -> None:
    seen: list[httpx2.Request] = []
    with model(DROPPED, httpx2.Response(503), seen=seen) as client, pytest.raises(httpx2.HTTPStatusError) as caught:
        read(prepare(EU, stored(), GIVEN), "the key", client, keeping([], seen))
    assert caught.value.__notes__ == [f"first answer: {MISSED}"]


@pytest.mark.parametrize(
    ("answer", "count"),
    [pytest.param("I could not decide.", 0, id="none"), pytest.param(REPLY + "\n" + LINE, 2, id="two")],
)
def test_an_answer_with_no_command_line_or_two_is_sent_back_with_the_rule(answer: str, count: int) -> None:
    problem = f"the answer must hold exactly one line beginning with fieldbook; it holds {count}"
    call, notes, asked = reading(answer, REPLY)
    assert asked[1][-1]["content"] == f"{AGAIN}\n{problem}"
    assert call == build(stored(), GIVEN, REPLY)[0]
    assert notes == [f"first answer: {problem}", FUNDER]


def test_a_record_the_template_refuses_is_sent_back_and_noted_short() -> None:
    problems = [
        (
            "type: Input should be 'grant', 'tender', 'rfp', 'eoi', 'framework', 'fellowship', 'prize', 'training', "
            "'post', 'call for papers' or 'other'"
        ),
        "summary.value: Input should be a valid string",
    ]
    _, notes, asked = reading(f'fieldbook --type "gift" --summary 5 --summary-quote "{GUIDE}"', REPLY)
    message = asked[1][-1]["content"]
    assert message == "\n".join([AGAIN, *problems])
    assert notes == [*(f"first answer: {problem}" for problem in problems), FUNDER]


def test_an_empty_value_is_sent_back_since_a_fact_not_given_has_no_value_at_all() -> None:
    problems = ["summary.value: String should have at least 1 character"]
    line = f'fieldbook --type "grant" --summary "" --summary-quote "{GUIDE}"'
    _, notes, asked = reading(line, REPLY)
    assert asked[1][-1]["content"] == "\n".join([AGAIN, *problems])
    assert notes == [*(f"first answer: {problem}" for problem in problems), FUNDER]


def test_an_answer_unusable_twice_raises_naming_both_answers_problems() -> None:
    seen: list[httpx2.Request] = []
    with model("I could not decide.", LINE + "\n" + LINE, seen=seen) as client, pytest.raises(ValueError) as caught:
        read(prepare(EU, stored(), GIVEN), "the key", client, keeping([], seen))
    assert str(caught.value) == (
        "first answer: the answer must hold exactly one line beginning with fieldbook; it holds 0; "
        "second answer: the answer must hold exactly one line beginning with fieldbook; it holds 2"
    )
    assert len(seen) == 2


def test_the_first_request_holds_the_instructions_and_the_text() -> None:
    seen: list[httpx2.Request] = []
    with model(REPLY, seen=seen) as client:
        read(prepare(EU, stored(), GIVEN), "the key", client, keeping([], seen))
    [request] = seen
    assert str(request.url) == "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    assert request.headers["Authorization"] == "Bearer the key"
    assert "the key" not in str(request.url)
    assert request.extensions["timeout"] == {"connect": 180, "read": 180, "write": 180, "pool": 180}
    body = json.loads(request.read())
    assert body["model"] == "gemini-3.5-flash-lite"
    assert body["messages"] == [
        {
            "role": "user",
            "content": f"{INSTRUCTIONS}\n-----BEGIN SOURCE TEXT-----\n{text(stored())}\n-----END SOURCE TEXT-----",
        }
    ]


def test_a_request_the_service_refuses_is_raised() -> None:
    seen: list[httpx2.Request] = []
    with model(httpx2.Response(503), seen=seen) as client, pytest.raises(httpx2.HTTPStatusError) as caught:
        read(prepare(EU, stored(), GIVEN), "the key", client, keeping([], seen))
    assert not hasattr(caught.value, "__notes__")


def test_the_instructions_hold_what_the_code_writes_and_their_example_builds() -> None:
    for label in extract.LABELS:
        assert f"`{label}`" in INSTRUCTIONS
    assert "`-----BEGIN SOURCE TEXT-----`" in INSTRUCTIONS
    assert "`-----END SOURCE TEXT-----`" in INSTRUCTIONS
    # Every flag the text writes, in its prose and in its example line, is one the code offers, and each fact's own
    # "not stated" flag is written.
    written = set(re.findall(r"--([a-z][a-z-]*)", INSTRUCTIONS))
    assert extract.ALONE <= written <= extract.QUOTED | extract.ALONE
    # The fields table names each fact the model gives, and its list of types is the type's own members.
    fields = set(re.findall(r"^\| ([a-z-]+) \|", INSTRUCTIONS, re.MULTILINE))
    assert fields == {flag for flag in extract.QUOTED if not flag.endswith("-quote")}
    [types] = re.findall(r"\| One of: (.+?) \|", INSTRUCTIONS)
    assert types.split(", ") == list(get_args(CallType.__value__))
    [example] = [line for line in INSTRUCTIONS.splitlines() if line.startswith("fieldbook ")]
    call, _ = build(stored(), GIVEN, example)
    assert call.funder == Named(name="Example Foundation", found=False)


def test_a_clean_first_answer_is_handed_on_as_sent() -> None:
    kept: list[tuple[RequestWord, int, str]] = []
    seen: list[httpx2.Request] = []
    with model(REPLY, seen=seen) as client:
        read(prepare(EU, stored(), GIVEN), "the key", client, keeping(kept, seen))
    assert kept == [("first answer", 1, REPLY)]


def test_both_answers_are_handed_on_after_a_second_try() -> None:
    kept: list[tuple[RequestWord, int, str]] = []
    seen: list[httpx2.Request] = []
    with model(DROPPED, REPLY, seen=seen) as client:
        read(prepare(EU, stored(), GIVEN), "the key", client, keeping(kept, seen))
    assert kept == [("first answer", 1, DROPPED), ("second answer", 2, REPLY)]


def test_both_answers_are_handed_on_when_the_reading_fails() -> None:
    kept: list[tuple[RequestWord, int, str]] = []
    seen: list[httpx2.Request] = []
    with model("I could not decide.", LINE + "\n" + LINE, seen=seen) as client, pytest.raises(ValueError):
        read(prepare(EU, stored(), GIVEN), "the key", client, keeping(kept, seen))
    assert kept == [("first answer", 1, "I could not decide."), ("second answer", 2, f"{LINE}\n{LINE}")]


def test_the_first_answer_is_handed_on_when_the_second_request_fails() -> None:
    kept: list[tuple[RequestWord, int, str]] = []
    seen: list[httpx2.Request] = []
    with model(DROPPED, httpx2.Response(503), seen=seen) as client, pytest.raises(httpx2.HTTPStatusError):
        read(prepare(EU, stored(), GIVEN), "the key", client, keeping(kept, seen))
    assert kept == [("first answer", 1, DROPPED)]


def test_each_answer_is_handed_on_exactly_as_sent() -> None:
    kept: list[tuple[RequestWord, int, str]] = []
    seen: list[httpx2.Request] = []
    first, second = f"\r\n {DROPPED}\n\n", f"  {REPLY}\r\n"
    with model(first, second, seen=seen) as client:
        read(prepare(EU, stored(), GIVEN), "the key", client, keeping(kept, seen))
    assert kept == [("first answer", 1, first), ("second answer", 2, second)]


class JudgedError(Exception):
    pass


def judged_until(reply: str) -> Prepared[Call]:
    # The call's reading, whose judging raises at the given reply, so a test sees what was handed on before it.
    prepared = prepare(EU, stored(), GIVEN)

    def use(answer: str) -> Answer[Call]:
        if answer == reply:
            raise JudgedError(answer)
        return prepared.use(answer)

    return replace(prepared, use=use)


def test_the_first_answer_is_handed_on_before_it_is_judged() -> None:
    kept: list[tuple[RequestWord, int, str]] = []
    seen: list[httpx2.Request] = []
    with model(REPLY, seen=seen) as client, pytest.raises(JudgedError):
        read(judged_until(REPLY), "the key", client, keeping(kept, seen))
    assert [(word, sent) for word, sent, _ in kept] == [("first answer", 1)]


def test_the_second_answer_is_handed_on_before_it_is_judged() -> None:
    kept: list[tuple[RequestWord, int, str]] = []
    seen: list[httpx2.Request] = []
    with model(DROPPED, REPLY, seen=seen) as client, pytest.raises(JudgedError):
        read(judged_until(REPLY), "the key", client, keeping(kept, seen))
    assert [(word, sent) for word, sent, _ in kept] == [("first answer", 1), ("second answer", 2)]


def test_a_reply_with_no_text_is_an_empty_answer_with_its_row_and_is_asked_once_more() -> None:
    kept: list[tuple[RequestWord, int, str]] = []
    seen: list[httpx2.Request] = []
    no_text = httpx2.Response(200, json={"choices": [{"message": {"content": None}}]})
    with model(no_text, REPLY, seen=seen) as client:
        read(prepare(EU, stored(), GIVEN), "the key", client, keeping(kept, seen))
    assert kept == [
        ("no text", 1, "the reply's message held no text"),
        ("first answer", 1, ""),
        ("second answer", 2, REPLY),
    ]


def test_an_own_item_s_request_turned_away_is_sent_once_more_after_a_minute() -> None:
    kept: list[tuple[RequestWord, int, str]] = []
    seen: list[httpx2.Request] = []
    waits: list[float] = []
    with model(httpx2.Response(429), REPLY, seen=seen) as client:
        read(prepare(EU, stored(), GIVEN), "the key", client, keeping(kept, seen), waits.append)
    assert [(word, sent) for word, sent, _ in kept] == [("turned away", 1), ("first answer", 2)]
    assert kept[0][2].startswith("httpx2.HTTPStatusError: Client error '429 Too Many Requests'")
    assert waits == [60.0]
    assert seen[0].read() == seen[1].read()


def test_a_fault_keeping_the_second_answer_carries_no_notes() -> None:
    kept: list[tuple[RequestWord, int, str]] = []
    seen: list[httpx2.Request] = []

    def keep(word: RequestWord, answer: str) -> None:
        if word == "second answer":
            raise ValueError("the second answer cannot be kept")
        kept.append((word, len(seen), answer))

    with model(DROPPED, REPLY, seen=seen) as client, pytest.raises(ValueError, match="cannot be kept") as caught:
        read(prepare(EU, stored(), GIVEN), "the key", client, keep)
    assert not hasattr(caught.value, "__notes__")
    assert kept == [("first answer", 1, DROPPED)]
