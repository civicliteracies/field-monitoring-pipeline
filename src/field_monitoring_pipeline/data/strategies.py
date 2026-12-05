"""Read one stored strategy into a strategy record.

A strategy comes by the reports' routes, so what was stored for it is what is stored for a report, and
the topic check reads it the same way: its title and its labels by name as its head, and its own text as
its body. The text the model reads is a labelled title line, then that text. The record takes the type,
the organisation whose strategy it is, the period it covers and the seven facts the model names: what
it aims to achieve, what it will work on, where, for whom, how, with whom and what changed since the last
one. Each is a value with its sentence; the period is its first and last year with one sentence. The
record also takes the topics the check made, with the link, the identifier and the names of the model and
the instructions. Each sentence is marked found or not found, and a note names each one not found, each
fact left empty and each year left empty, and why.

A document of another kind already held is read once more for the strategies it names, with instructions
of its own: one command line per strategy, or the one line that says none. Each line gives a strategy its
title, its type and its facts, each sentence searched for in that document; a strategy found so is checked
on its line's title and the sentences its line quotes. Its notes speak of the document it was found in.
"""

from pydantic import TypeAdapter, ValidationError

from field_monitoring_pipeline.data.fetch import Posted
from field_monitoring_pipeline.data.models import Period, Quoted, Strategy, StrategyType, Topic
from field_monitoring_pipeline.data.reading import (
    AGAIN,
    MARKED_NOT_STATED,
    MODEL,
    NOT_MENTIONED,
    Answer,
    Found,
    Prepared,
    Refused,
    Usable,
    fact_notes,
    flags,
    found,
    line,
    pair,
    prepare_found,
    refusals,
    sentence_misses,
    tidy,
)
from field_monitoring_pipeline.data.reports import FOUND_PARTS, Stored, stored_copy
from field_monitoring_pipeline.data.store import Downloaded, Saved
from field_monitoring_pipeline.data.tags import Subject

INSTRUCTIONS = "strategies-v1"
# The facts the model names as a value with its sentence, in the record's own order.
FACTS = ("organisation", "aims", "work", "area", "audience", "approach", "partners", "changes")
# The period is two years with one sentence, so it has flags of its own.
PERIOD = "period"
YEARS = ("start", "end")
QUOTED = frozenset({
    "type",
    *FACTS,
    *(f"{fact}-quote" for fact in FACTS),
    *(f"{PERIOD}-{year}" for year in YEARS),
    f"{PERIOD}-quote",
})
ALONE = frozenset(f"{name}-not-stated" for name in (*FACTS, PERIOD, *(f"{PERIOD}-{year}" for year in YEARS)))
# How a note names each fact, in the record's own order.
NAMES = {
    "organisation": "organisation",
    PERIOD: "period",
    "aims": "what it aims to achieve",
    "work": "what it will work on",
    "area": "where",
    "audience": "for whom",
    "approach": "how",
    "partners": "with whom",
    "changes": "what changed since the last one",
}


def _period(given: dict[str, object], words: str) -> dict[str, object] | None:
    # Absent when the answer gives neither year; a year it does not give is left empty.
    if not any(f"{PERIOD}-{year}" in given for year in YEARS):
        return None
    quote = given.get(f"{PERIOD}-quote")
    years = {year: given.get(f"{PERIOD}-{year}") for year in YEARS}
    return {**years, "quote": quote, "found": found(quote, words)}


def _given(given: dict[str, object], words: str) -> dict[str, object]:
    # What one command line gives of a strategy: its type, its period and each fact, by the record's names.
    return {
        "type": given.get("type"),
        PERIOD: _period(given, words),
        **{fact: pair(given, fact, words) for fact in FACTS},
    }


def _year_notes(period: Period | None, given: dict[str, object]) -> list[str]:
    # A year left empty in a period that is given is noted like any empty fact: marked not stated, or not mentioned.
    if period is None:
        return []
    years = (("start", "the period's first year", period.start), ("end", "the period's last year", period.end))
    return [
        f"{label}: {MARKED_NOT_STATED if f'{PERIOD}-{name}-not-stated' in given else NOT_MENTIONED}"
        for name, label, year in years
        if year is None
    ]


def _facts(strategy: Strategy) -> dict[str, Quoted | Period | None]:
    return {name: getattr(strategy, name) for name in NAMES}


def _build(stored: Stored, topics: tuple[Topic, ...], reply: str) -> tuple[Strategy, list[str]]:
    given = flags(line(reply), alone=ALONE, quoted=QUOTED, plain_words=frozenset())
    strategy = Strategy.model_validate({
        "title": stored.title,
        **_given(given, stored.words),
        "topics": topics,
        "link": stored.link,
        "identifier": stored.identifier,
        "model": MODEL,
        "instructions": INSTRUCTIONS,
    })
    return strategy, [*fact_notes(NAMES, _facts(strategy), given, "strategy"), *_year_notes(strategy.period, given)]


def _use(stored: Stored, topics: tuple[Topic, ...], reply: str) -> Answer[Strategy]:
    try:
        strategy, notes = _build(stored, topics, reply)
    except ValidationError as error:
        return Refused(refusals(error))
    except ValueError as error:
        return Refused([str(error)])
    return Usable(record=strategy, notes=notes, misses=sentence_misses(_facts(strategy)))


def prepare(item: Saved, kept: Posted | Downloaded, topics: tuple[Topic, ...]) -> Prepared[Strategy]:
    # The text is made first, so a file that cannot be read fails the strategy before any request.
    stored = stored_copy(item, kept)
    return Prepared(
        text=stored.text, instructions=INSTRUCTIONS, again=AGAIN, use=lambda reply: _use(stored, topics, reply)
    )


HELD = "strategies-held-v1"
# A found strategy's title is the model's, so only a held document's line gives one.
HELD_QUOTED = QUOTED | {"title"}
# What one line gives of a strategy is checked by the record's own types before the topic check, each by its name.
_TYPE: TypeAdapter[dict[str, StrategyType]] = TypeAdapter(dict[str, StrategyType])
_PERIOD: TypeAdapter[dict[str, Period | None]] = TypeAdapter(dict[str, Period | None])
_QUOTED: TypeAdapter[dict[str, Quoted | None]] = TypeAdapter(dict[str, Quoted | None])


def _found(document: str, order: int, command: str) -> tuple[Found[Strategy], list[str]]:
    given = flags(command, alone=ALONE, quoted=HELD_QUOTED, plain_words=frozenset())
    title = given.get("title")
    if not isinstance(title, str) or not tidy(title):
        raise ValueError("--title must give the strategy's title")
    gave = _given(given, document)
    kind = _TYPE.validate_python({"type": gave["type"]})["type"]
    period = _PERIOD.validate_python({PERIOD: gave[PERIOD]})[PERIOD]
    quoted = _QUOTED.validate_python({fact: gave[fact] for fact in FACTS})
    facts: dict[str, Quoted | Period | None] = {**quoted, PERIOD: period}

    def record(item: Saved, topics: tuple[Topic, ...]) -> Strategy:
        return Strategy.model_validate({
            "title": tidy(title),
            "type": kind,
            **facts,
            "topics": topics,
            "link": item.link,
            "identifier": item.identifier,
            "model": MODEL,
            "instructions": HELD,
        })

    sentences = " ".join(box.quote for name in NAMES if (box := facts[name]) is not None)
    item = Found(
        order=order,
        # A found strategy is checked on its line's title, and on the sentences its line quotes as its body.
        subject=Subject(title=tidy(title), other_titles=(), body=sentences, parts=FOUND_PARTS),
        record=record,
        notes=[*fact_notes(NAMES, facts, given, "document it was found in"), *_year_notes(period, given)],
    )
    return item, sentence_misses({name: facts[name] for name in NAMES})


def prepare_held(text: str, earlier: tuple[str, ...]) -> Prepared[list[Found[Strategy]]]:
    # The strategies a document of another kind names, one per command line of the answer.
    return prepare_found(text, earlier, HELD, _found)
