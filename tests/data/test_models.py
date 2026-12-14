import datetime as dt
from typing import Any, get_args

import pytest
from pydantic import BaseModel, ValidationError

from field_monitoring_pipeline.data import extract
from field_monitoring_pipeline.data.models import (
    Activity,
    Budget,
    Call,
    CallInstructions,
    Commitment,
    Dated,
    Deadline,
    Description,
    Document,
    Event,
    FoundProject,
    IatiProject,
    Named,
    Opening,
    Organisation,
    Period,
    Place,
    Quoted,
    Report,
    Sector,
    Strategy,
    Topic,
)
from field_monitoring_pipeline.data.record import read_card
from field_monitoring_pipeline.presentation.write import card

LINK = "https://Example.org/Calls/One"
CALL: dict[str, Any] = {
    "title": "Grants for Local Civic Data Projects",
    "type": "grant",
    "funder": None,
    "opening": None,
    "deadline": {"date": "2031-10-05", "quote": "Applications close on 5 October 2031.", "found": True},
    "budget": None,
    "summary": {"value": "Funds small teams", "quote": "We fund small teams.", "found": True},
    "eligibility": None,
    "area": None,
    "topics": [{"name": "AI-and-civic", "mark": "primary"}],
    "link": LINK,
    "identifier": "CIVIC-DATA-2031-01",
    "model": "gemini-3.5-flash-lite",
    "instructions": extract.INSTRUCTIONS,
}
OPENING: dict[str, Any] = {"date": "2019-03-01", "quote": "Opening for submission: 1 March 2019.", "found": True}
TOPIC: dict[str, Any] = {"name": "AI-and-civic", "mark": "primary"}
REPORT: dict[str, Any] = {
    "title": "Data for smallholder farmers",
    "type": "evaluation",
    "organisation": None,
    "audience": None,
    "methodology": None,
    "results": {"value": "4 000 farmers reached", "quote": "By June, 4 000 farmers had joined.", "found": True},
    "duration": None,
    "area": None,
    "published": "2026-09-08",
    "topics": [TOPIC],
    "link": LINK,
    "identifier": LINK,
    "model": "gemini-3.5-flash-lite",
    "instructions": "reports-v1",
}
PERIOD: dict[str, Any] = {"start": 2025, "end": 2029, "quote": "Our work from 2025 to 2029.", "found": True}
STRATEGY: dict[str, Any] = {
    "title": "Example Trust Strategy 2025-2029",
    "type": "institutional",
    "organisation": None,
    "period": PERIOD,
    "aims": None,
    "work": {"value": "budget transparency", "quote": "We fund budget transparency.", "found": True},
    "area": None,
    "audience": None,
    "approach": None,
    "partners": None,
    "changes": None,
    "topics": [TOPIC],
    "link": LINK,
    "identifier": LINK,
    "model": "gemini-3.5-flash-lite",
    "instructions": "strategies-v1",
}
# A funded project's record and each of its parts, as IATI's record gives them and as a held document names one.
PROJECT_PARTS: list[tuple[type[BaseModel], dict[str, Any]]] = [
    (Description, {"line": "description", "type": "general", "text": "A grant."}),
    (Dated, {"line": "activity-date", "date": "2025-01-01"}),
    (Place, {"line": "recipient-country", "kind": "country", "code": "KE", "name": None, "percentage": "100"}),
    (Sector, {"line": "sector", "vocabulary": "1", "code": "15153", "name": None}),
    (Organisation, {"line": "participating-org", "name": "Org", "reference": None, "roles": ["funding"]}),
    (Commitment, {"line": "transaction", "kind": "outgoing", "value": "5", "date": "2025-01-01", "currency": "EUR"}),
    (
        Budget,
        {"line": "budget", "kind": None, "status": None, "value": "5", "currency": "EUR", "start": None, "end": None},
    ),
    (Document, {"line": "document-link", "url": LINK, "category": "A08", "format": None, "title": None}),
]
EMPTY = ("descriptions", "places", "sectors", "organisations", "commitments", "budgets", "documents")
ACTIVITY: dict[str, Any] = {
    "title": "A grant",
    "status": "implementation",
    **dict.fromkeys(("planned_start", "actual_start", "planned_end", "actual_end")),
    **{name: [] for name in EMPTY},
}
FOUND_PROJECT: dict[str, Any] = {
    "title": "A project",
    **dict.fromkeys(("organisations", "places", "amount", "start", "end")),
    "topics": [TOPIC],
    "link": LINK,
    "identifier": LINK,
    "model": "gemini-3.5-flash-lite",
    "instructions": "projects-held-v1",
}
EVENT: dict[str, Any] = {
    "title": "Open Data Week",
    "type": "conference",
    **dict.fromkeys(("attendance", "end", "place", "organiser", "registration", "proposal", "summary")),
    "start": OPENING,
    "topics": [TOPIC],
    "link": LINK,
    "identifier": LINK,
    "model": "gemini-3.5-flash-lite",
    "instructions": "events-v1",
}
KNOWN: list[tuple[type[BaseModel], dict[str, Any]]] = [
    (Quoted, {"value": "v", "quote": "q", "found": True}),
    (Opening, OPENING),
    (Deadline, {"date": None, "quote": "q", "found": False}),
    (Named, {"name": "n", "found": True}),
    (Call, CALL),
    (Topic, TOPIC),
    (Report, REPORT),
    (Period, PERIOD),
    (Strategy, STRATEGY),
    *PROJECT_PARTS,
    (Activity, ACTIVITY),
    (IatiProject, ACTIVITY | {"grade": "sure", "topics": [TOPIC], "link": LINK, "identifier": "XM-1-0001"}),
    (FoundProject, FOUND_PROJECT),
    (Event, EVENT),
]


def test_a_call_with_a_deadline_builds() -> None:
    call = Call.model_validate(CALL)
    assert call.deadline.date == dt.date(2031, 10, 5)
    assert call.link == LINK


def test_a_call_with_no_deadline_builds() -> None:
    call = Call.model_validate(
        CALL | {"deadline": {"date": None, "quote": "Applications are accepted all year.", "found": True}}
    )
    assert call.deadline.date is None


@pytest.mark.parametrize("date", ["soon", "2031-02-30"])
def test_a_deadline_that_is_not_a_real_date_is_refused(date: str) -> None:
    with pytest.raises(ValidationError):
        Call.model_validate(CALL | {"deadline": {"date": date, "quote": "q", "found": True}})


def test_a_deadline_in_the_past_is_accepted() -> None:
    call = Call.model_validate(CALL | {"deadline": {"date": "2019-01-01", "quote": "q", "found": True}})
    assert call.deadline.date == dt.date(2019, 1, 1)


@pytest.mark.parametrize(("shape", "known"), KNOWN)
def test_a_field_the_template_does_not_know_is_refused(shape: type[BaseModel], known: dict[str, Any]) -> None:
    shape.model_validate(known)
    with pytest.raises(ValidationError):
        shape.model_validate(known | {"added": "x"})


@pytest.mark.parametrize("field", list(CALL))
def test_a_call_with_a_field_left_out_is_refused(field: str) -> None:
    with pytest.raises(ValidationError, match=field):
        Call.model_validate({name: value for name, value in CALL.items() if name != field})


@pytest.mark.parametrize("field", list(REPORT))
def test_a_report_with_a_field_left_out_is_refused(field: str) -> None:
    with pytest.raises(ValidationError, match=field):
        Report.model_validate({name: value for name, value in REPORT.items() if name != field})


@pytest.mark.parametrize("field", list(STRATEGY))
def test_a_strategy_with_a_field_left_out_is_refused(field: str) -> None:
    with pytest.raises(ValidationError, match=field):
        Strategy.model_validate({name: value for name, value in STRATEGY.items() if name != field})


def test_a_strategy_builds_with_its_years_and_needs_a_topic() -> None:
    period = Strategy.model_validate(STRATEGY).period
    assert period is not None
    assert (period.start, period.end) == (2025, 2029)
    with pytest.raises(ValidationError, match="topics"):
        Strategy.model_validate(STRATEGY | {"topics": []})


@pytest.mark.parametrize("year", [999, 10000, "soon"], ids=["three digits", "five digits", "a word"])
def test_a_year_that_is_not_four_digits_is_refused(year: object) -> None:
    with pytest.raises(ValidationError, match="start"):
        Period.model_validate(PERIOD | {"start": year})


def test_a_report_builds_with_its_day_and_needs_a_topic() -> None:
    assert Report.model_validate(REPORT).published == dt.date(2026, 9, 8)
    with pytest.raises(ValidationError, match="topics"):
        Report.model_validate(REPORT | {"topics": []})


@pytest.mark.parametrize(("shape", "known"), [*KNOWN[:4], (Period, PERIOD)])
@pytest.mark.parametrize("mark", [{}, {"found": None}], ids=["left out", "empty"])
def test_a_checked_value_without_its_mark_is_refused(
    shape: type[BaseModel], known: dict[str, Any], mark: dict[str, Any]
) -> None:
    unmarked = {name: value for name, value in known.items() if name != "found"}
    with pytest.raises(ValidationError, match="found"):
        shape.model_validate(unmarked | mark)


def test_a_value_or_a_name_given_is_never_empty() -> None:
    # A fact the source does not give has no value at all, so an empty value means nothing anywhere.
    quoted = {"value": "x", "quote": "A sentence.", "found": True}
    assert Quoted.model_validate(quoted).value == "x"
    with pytest.raises(ValidationError, match="value"):
        Quoted.model_validate(quoted | {"value": ""})
    assert Named.model_validate({"name": "x", "found": True}).name == "x"
    with pytest.raises(ValidationError, match="name"):
        Named.model_validate({"name": "", "found": True})


@pytest.mark.parametrize("opening", [OPENING, None])
def test_a_call_builds_with_an_opening_date_and_with_none(opening: dict[str, Any] | None) -> None:
    call = Call.model_validate(CALL | {"opening": opening})
    assert (call.opening is None) == (opening is None)
    if call.opening is not None:
        assert call.opening.date == dt.date(2019, 3, 1)


@pytest.mark.parametrize(
    "opening", [{"date": "next spring", "quote": "q", "found": True}, {"date": "2027-05-13", "found": True}]
)
def test_an_opening_date_that_breaks_its_rules_is_refused(opening: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Call.model_validate(CALL | {"opening": opening})


def test_a_mark_other_than_the_two_is_refused() -> None:
    with pytest.raises(ValidationError, match="mark"):
        Topic.model_validate(TOPIC | {"mark": "Secondary"})


def test_a_call_keeps_its_topics_in_order_and_needs_one() -> None:
    two = [{"name": "data-journalism", "mark": "secondary"}, TOPIC]
    assert Call.model_validate(CALL | {"topics": two}).topics == (
        Topic(name="data-journalism", mark="secondary"),
        Topic(name="AI-and-civic", mark="primary"),
    )
    with pytest.raises(ValidationError, match="topics"):
        Call.model_validate(CALL | {"topics": []})


# The cards kept on the data branch hold "v3", and the reader now writes "v4": a card of every word the type names
# reads back.
@pytest.mark.parametrize("instructions", get_args(CallInstructions.__value__))
def test_a_call_card_of_every_instructions_word_reads_back(instructions: CallInstructions) -> None:
    call = Call.model_validate(CALL | {"instructions": instructions})
    assert read_card("calls", card(call)) == call


def test_the_call_instructions_words_hold_the_kept_cards_word_and_the_one_the_reader_writes() -> None:
    assert {"v3", extract.INSTRUCTIONS} <= set(get_args(CallInstructions.__value__))


def test_a_call_with_an_instructions_word_no_reader_wrote_is_refused() -> None:
    with pytest.raises(ValidationError, match="instructions"):
        Call.model_validate(CALL | {"instructions": "v2"})
