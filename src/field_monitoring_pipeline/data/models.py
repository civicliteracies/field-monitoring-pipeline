"""Define the typed shapes the run passes from step to step: a funding call, a report, a strategy, a funded project and
an event.

A call has a title, a type, a funder, an opening date, a deadline, a budget, a summary, who can
apply, where, its topics, and a link, and it names the call's identifier, as the source gives it or
else the call's full address, and the model and the instructions that read it. Both dates, the
budget, the summary, who can apply and where each carry a sentence beside the value, so a person can
check it. Each of those sentences, and the funder's name, carries a mark saying whether it was found
in the text the model read. Where the source gives a date or the budget in a labelled field, that
sentence is the field written out as one plain line. The funder, the opening date, the budget, who
can apply and where are empty when the source does not give them, and a call with no deadline stays
open. A call has at least one topic, and each carries its name and the mark it had on the topic list
that day, primary or secondary. This template refuses a call with a field missing, a field added, no
topic, or a date it cannot read. It accepts a date in the past, and keeps the link exactly as
given. A call cannot be changed once it is made.

A report has a title, a type, the date its source gives, its topics and a link, and it names its
identifier and the model and the instructions that read it. The organisation doing the work, the
audience, the methodology, the results, the duration and where each carry a sentence beside the value,
and each is empty when the source does not give it; the date is empty when the source gives none. A
report holds the same rules as a call: at least one topic, no field missing or added, never changed.

A strategy has a title, a type, its topics and a link, and it names its identifier and the model and
the instructions that read it. The organisation whose strategy it is, and what it aims to achieve, what
it will work on, where, for whom, how, with whom and what changed since the last one, each carry a
sentence beside the value. The period it covers is a first and a last year with one sentence, and a year
is a whole number of four digits. Each is empty when the strategy does not give it. A strategy holds the
same rules as a call.

A funded project is one of two records. A project from IATI holds what its record gives as fields: its title
and its status as they are, then each other fact with the field written out as one plain line beside it: each
description with its type, its planned and actual start and end, each place, each sector, each organisation
once with every role it holds, each commitment with its kind, value, date and currency, each budget when it
gives no outgoing commitment, and each document it links with its category and the format it declares; then
its grade, its topics, its link and its identifier. A project found in a document already held holds what the
model found there, each with its sentence and its mark: the organisations, the places, the amount, and the
start and end dates; then its topics, its link, its identifier, and the model and the instructions that read
it. Only a project from IATI has a grade. A name or a description's text is never empty, the word "None" or
the words "not stated"; a fact the source does not give has no value. A project holds the same rules as a
call.

An event has a title, a type and its start date, and may say how it is held: online, in person or mixed. Its
end date, its place, its organiser, the deadline to register, the deadline to propose a session and its
summary each carry a sentence beside the value, and each is empty when its page does not give it. It has its
topics and a link, and it names its identifier and the model and the instructions that read it. An event
holds the same rules as a call.
"""

import datetime as dt
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

type CallType = Literal[
    "grant", "tender", "rfp", "eoi", "framework", "fellowship", "prize", "training", "post", "call for papers", "other"
]
# The feed gives a card's marks in this order.
type Mark = Literal["primary", "secondary"]
# The kinds of item the run collects: the command's word, its folder's name, and a source's kind on the watch list.
type Kind = Literal["calls", "reports", "strategies", "projects", "events"]
# The kinds whose documents a later kind's run reads once more.
type Held = Literal["calls", "reports", "strategies"]
# The kinds whose items are stored as a downloaded page or file: every kind but funded projects.
type Paged = Literal["calls", "reports", "strategies", "events"]
# What a reading's text and a card say for a fact the source does not give.
NOT_STATED = "not stated"


class Quoted(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # A value given is never empty: a fact the source does not give has no value at all.
    value: Annotated[str, Field(min_length=1)]
    quote: str
    found: bool


class Opening(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    date: dt.date
    quote: str
    found: bool


class Deadline(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    date: dt.date | None
    quote: str
    found: bool


class Topic(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    mark: Mark


class Named(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: Annotated[str, Field(min_length=1)]
    found: bool


# Every instructions word a call card has been written with, kept as the report words are (below).
type CallInstructions = Literal["v3", "v4"]


class Call(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str
    type: CallType
    funder: Named | None
    opening: Opening | None
    deadline: Deadline
    budget: Quoted | None
    summary: Quoted
    eligibility: Quoted | None
    area: Quoted | None
    topics: Annotated[tuple[Topic, ...], Field(min_length=1)]
    link: str
    identifier: str
    model: str
    instructions: CallInstructions


type ReportType = Literal["project results report", "evaluation", "annual report", "research or case study"]
# Every instructions word a report card has been written with. A word stays when its version is replaced, since the
# cards it wrote are kept and are shown as written.
type ReportInstructions = Literal["reports-v1", "reports-held-v1"]


class Report(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str
    type: ReportType
    organisation: Quoted | None
    audience: Quoted | None
    methodology: Quoted | None
    results: Quoted | None
    duration: Quoted | None
    area: Quoted | None
    published: dt.date | None
    topics: Annotated[tuple[Topic, ...], Field(min_length=1)]
    link: str
    identifier: str
    model: str
    instructions: ReportInstructions


type StrategyType = Literal["institutional", "country", "sector", "thematic"]
type Year = Annotated[int, Field(ge=1000, le=9999)]


class Period(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    start: Year | None
    end: Year | None
    quote: str
    found: bool


# Every instructions word a strategy's record has been written with, kept as the report words are.
type StrategyInstructions = Literal["strategies-v1", "strategies-held-v1"]


class Strategy(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str
    type: StrategyType
    organisation: Quoted | None
    period: Period | None
    aims: Quoted | None
    work: Quoted | None
    area: Quoted | None
    audience: Quoted | None
    approach: Quoted | None
    partners: Quoted | None
    changes: Quoted | None
    topics: Annotated[tuple[Topic, ...], Field(min_length=1)]
    link: str
    identifier: str
    model: str
    instructions: StrategyInstructions


def _stated(text: str) -> str:
    if not text.strip() or text.strip() in {"None", NOT_STATED}:
        raise ValueError(f"a stated text cannot be {text!r}")
    return text


# A text a source gave: never empty, the word "None" or the words "not stated".
type Stated = Annotated[str, AfterValidator(_stated)]
type ProjectStatus = Literal["implementation", "finalisation", "closed"]
type DescriptionType = Literal["general", "objectives", "target groups", "other"]
type Role = Literal["funding", "accountable", "extending", "implementing"]
type CommitmentKind = Literal["outgoing", "incoming"]
type BudgetKind = Literal["original", "revised"]
type BudgetStatus = Literal["indicative", "committed"]
type Grade = Literal["sure", "likely"]


class _Fact(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # The field it was copied from, written out as one plain line.
    line: str


class Description(_Fact):
    type: DescriptionType | None
    text: Stated


class Dated(_Fact):
    date: dt.date


class Place(_Fact):
    kind: Literal["country", "region"]
    code: str
    name: Stated | None
    percentage: Decimal | None


class Sector(_Fact):
    vocabulary: str | None
    code: str
    name: Stated | None


class Organisation(_Fact):
    name: Stated | None
    reference: str | None
    roles: Annotated[tuple[Role, ...], Field(min_length=1)]


class Commitment(_Fact):
    kind: CommitmentKind
    value: Decimal
    date: dt.date
    currency: str


class Budget(_Fact):
    kind: BudgetKind | None
    status: BudgetStatus | None
    value: Decimal
    currency: str
    start: dt.date | None
    end: dt.date | None


class Document(_Fact):
    url: str
    category: str
    format: str | None
    title: Stated | None


class Activity(BaseModel):
    # What a project's IATI record gives, read before its topics and grade are known.
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str
    descriptions: tuple[Description, ...]
    status: ProjectStatus
    planned_start: Dated | None
    actual_start: Dated | None
    planned_end: Dated | None
    actual_end: Dated | None
    places: tuple[Place, ...]
    sectors: tuple[Sector, ...]
    organisations: tuple[Organisation, ...]
    commitments: tuple[Commitment, ...]
    budgets: tuple[Budget, ...]
    documents: tuple[Document, ...]


class IatiProject(Activity):
    grade: Grade
    topics: Annotated[tuple[Topic, ...], Field(min_length=1)]
    link: str
    identifier: str


# Every instructions word a found project's record has been written with, kept as the report words are.
type ProjectInstructions = Literal["projects-held-v1"]


class FoundProject(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str
    organisations: Quoted | None
    places: Quoted | None
    amount: Quoted | None
    start: Opening | None
    end: Opening | None
    topics: Annotated[tuple[Topic, ...], Field(min_length=1)]
    link: str
    identifier: str
    model: str
    instructions: ProjectInstructions


type Project = IatiProject | FoundProject


type EventType = Literal["conference", "workshop or training", "webinar or talk", "hackathon"]
# How an event is held.
type Attendance = Literal["online", "in person", "mixed"]


# Every instructions word an event card has been written with, kept as the report words are.
type EventInstructions = Literal["events-v1", "events-held-v1"]


class Event(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    title: str
    type: EventType
    attendance: Attendance | None
    start: Opening
    end: Opening | None
    place: Quoted | None
    organiser: Quoted | None
    registration: Opening | None
    proposal: Opening | None
    summary: Quoted | None
    topics: Annotated[tuple[Topic, ...], Field(min_length=1)]
    link: str
    identifier: str
    model: str
    instructions: EventInstructions
