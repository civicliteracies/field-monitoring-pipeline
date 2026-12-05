"""Make a funded project's record: from IATI's record by our code, or from a document already held by the model.

A project from IATI is checked against the topic list on its title, its funder's own sector labels and the names
of its five-digit sector codes as its head, and its descriptions as its body. A code's name comes from IATI's
sector list as kept beside the topic list; a code the copy does not hold gives no name and is noted. A kept
project's record holds what its IATI record gives, its grade, its topics, its public page as its link and its IATI
identifier. Its notes give its grade first, then each of these facts it does not state: a description, a
description's type, a place, an organisation's name, a commitment, a budget's kind and a budget's status.

A document of another kind already held is read once more for the projects it names, with instructions of its
own: one command line per project, or the one line that says none. Each line gives a project its title, the
organisations, the places, the amount, and the start and end dates, each with its sentence searched for in that
document; a project found so is checked on its line's title and the sentences its line quotes.
"""

from collections.abc import Mapping

from pydantic import TypeAdapter

from field_monitoring_pipeline.data.iati import in_dac, link
from field_monitoring_pipeline.data.models import Activity, FoundProject, IatiProject, Opening, Quoted, Topic
from field_monitoring_pipeline.data.reading import (
    MODEL,
    Found,
    Prepared,
    fact_notes,
    flags,
    found,
    pair,
    prepare_found,
    sentence_misses,
    tidy,
)
from field_monitoring_pipeline.data.reports import FOUND_PARTS
from field_monitoring_pipeline.data.settings import TopicList
from field_monitoring_pipeline.data.store import Saved
from field_monitoring_pipeline.data.tags import Parts, Subject, grade

PARTS = Parts(head="title, labels and sector names", body="descriptions")
# The vocabulary IATI gives a funder's own sector labels.
OWN = "99"
CODE = 5


def _codes(record: Activity, listed: TopicList) -> tuple[str, ...]:
    return tuple(
        sector.code
        for sector in record.sectors
        if in_dac(sector.vocabulary) and len(sector.code) == CODE and sector.code not in listed.codes_not_named
    )


def subject(record: Activity, listed: TopicList, names: Mapping[str, str]) -> Subject:
    labels = [sector.name for sector in record.sectors if sector.vocabulary == OWN and sector.name is not None]
    codes = _codes(record, listed)
    return Subject(
        title=record.title,
        other_titles=(*labels, *(names[code] for code in codes if code in names)),
        body=" ".join(description.text for description in record.descriptions),
        parts=PARTS,
        codes=codes,
    )


def project(record: Activity, item: Saved, listed: TopicList, topics: tuple[Topic, ...]) -> IatiProject:
    texts = tuple(description.text for description in record.descriptions)
    return IatiProject.model_validate({
        **record.model_dump(),
        "grade": grade(listed, record.title, texts),
        "topics": topics,
        "link": link(item.identifier),
        "identifier": item.identifier,
    })


def notes(made: IatiProject, listed: TopicList, names: Mapping[str, str]) -> list[str]:
    # The grade first, then each code with no name, then each fact the record does not state.
    absent = {
        "a description": not made.descriptions,
        "a description's type": any(each.type is None for each in made.descriptions),
        "a place": not made.places,
        "an organisation's name": any(each.name is None for each in made.organisations),
        "a commitment": not made.commitments,
        "a budget's kind": any(each.kind is None for each in made.budgets),
        "a budget's status": any(each.status is None for each in made.budgets),
    }
    unnamed = [code for code in _codes(made, listed) if code not in names]
    return [
        f"grade: {made.grade}",
        *(f"sector code {code} is not on the sector list kept" for code in unnamed),
        *(f"not stated: {fact}" for fact, missing in absent.items() if missing),
    ]


HELD = "projects-held-v1"
# The facts the model names as a value with its sentence, and the two dates, in the record's own order.
FACTS = ("organisations", "places", "amount")
DATES = ("start", "end")
NAMES = {
    "organisations": "organisations",
    "places": "places",
    "amount": "amount",
    "start": "start date",
    "end": "end date",
}
QUOTED = frozenset({"title", *FACTS, *DATES, *(f"{name}-quote" for name in (*FACTS, *DATES))})
ALONE = frozenset(f"{name}-not-stated" for name in (*FACTS, *DATES))
_QUOTED: TypeAdapter[dict[str, Quoted | None]] = TypeAdapter(dict[str, Quoted | None])
_DATED: TypeAdapter[dict[str, Opening | None]] = TypeAdapter(dict[str, Opening | None])


def _dated(given: dict[str, object], name: str, words: str) -> dict[str, object] | None:
    if name not in given:
        return None
    quote = given.get(f"{name}-quote")
    return {"date": given[name], "quote": quote, "found": found(quote, words)}


def _found(document: str, order: int, command: str) -> tuple[Found[FoundProject], list[str]]:
    given = flags(command, alone=ALONE, quoted=QUOTED, plain_words=frozenset())
    title = given.get("title")
    if not isinstance(title, str) or not tidy(title):
        raise ValueError("--title must give the project's title")
    quoted = _QUOTED.validate_python({fact: pair(given, fact, document) for fact in FACTS})
    dated = _DATED.validate_python({name: _dated(given, name, document) for name in DATES})
    facts: dict[str, Quoted | Opening | None] = {**quoted, **dated}

    def record(item: Saved, topics: tuple[Topic, ...]) -> FoundProject:
        return FoundProject.model_validate({
            "title": tidy(title),
            **facts,
            "topics": topics,
            "link": item.link,
            "identifier": item.identifier,
            "model": MODEL,
            "instructions": HELD,
        })

    boxes = [box for name in NAMES if (box := facts[name]) is not None]
    item = Found(
        order=order,
        # A found project is checked on its line's title, and on the sentences its line quotes as its body.
        subject=Subject(
            title=tidy(title), other_titles=(), body=" ".join(box.quote for box in boxes), parts=FOUND_PARTS
        ),
        record=record,
        notes=fact_notes(NAMES, facts, given, "document it was found in"),
    )
    return item, sentence_misses({name: facts[name] for name in NAMES})


def prepare_held(text: str, earlier: tuple[str, ...]) -> Prepared[list[Found[FoundProject]]]:
    # The projects a document of another kind names, one per command line of the answer.
    return prepare_found(text, earlier, HELD, _found)
