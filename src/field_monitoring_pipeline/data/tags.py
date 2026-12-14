"""Read the topic list, and decide before any request whether a stored item is in CLI's field.

The topic list is one file, read whole in one step, so an error names the entry it is in. The run stops
when a topic a source names is not on the list, or when the list breaks one of its own rules.

The check is given an item's title, any other title its source gives it (the title and these are its
head), its body, and the topics its source names. A phrase matches as a whole phrase, preceded and
followed by anything that is not a letter or a digit, with both sides read in one form (`phrases.form`).
A cancelling name is taken out of the text before matching wherever it appears, a longer form such as a
plural included, so no phrase inside it counts, except that a funded project's title, tested for another
sector, and its grade are read as they are. Every phrase found in the head gives its topic, a weak
one included, unless the title holds no phrase and names another sector. In the body, two different
phrases that are not weak give their topics when they stand within ten words of each other: different
in form, at places that do not overlap, and neither inside a longer phrase found there, so one mention of
a phrase that holds others is one phrase.
An item with any topic, or whose source names topics, is kept with its topics, in the list's order, each
once, with its mark. Any other item is set aside, with a reason in two halves: what the head gave (no
phrase, a phrase only inside a cancelling name, or a title naming another sector), then that the body
held no near pair. The reason calls the head and the body by the names the item's subject gives them, such
as a call's titles and description.

A funded project from IATI is checked by its own rule, its descriptions read whole and not by nearness: every
phrase in its head or its body gives its topic, except a weak phrase in the body when the body holds no phrase
that is not weak and the head holds none; a general word in the body, on a project with sector codes, none of them
in CLI's field, when the head holds no phrase and the body fewer than two different phrases that are not weak;
and every phrase when the title names another sector and holds none. A project set aside has the reason:
no phrase, a phrase only inside a cancelling name, each phrase dropped and why, or the title naming another
sector. A kept project is graded sure when its title holds a phrase, or its title and descriptions hold two
different phrases that are not weak, and likely otherwise. In the projects' rule and the grade, two phrases are
different when they differ in form, a phrase inside a longer one included.
"""

import re
import tomllib
from dataclasses import dataclass
from functools import cache
from pathlib import Path

from pydantic import BaseModel, ConfigDict

from field_monitoring_pipeline.data.models import Grade, Topic
from field_monitoring_pipeline.data.phrases import Phrase, form
from field_monitoring_pipeline.data.settings import TopicList

NEAR = 10
# The same distance as the reasons and the help write it.
NEAR_IN_WORDS = "ten"


@dataclass(frozen=True)
class Parts:
    # What a reason calls an item's head and its body.
    head: str
    body: str


def no_title_match(parts: Parts) -> str:
    return f"no phrase of the topic list in the {parts.head}"


def not_near(parts: Parts) -> str:
    return f"in the {parts.body}, no two different phrases that are not weak within {NEAR_IN_WORDS} words of each other"


@dataclass(frozen=True)
class Subject:
    title: str
    other_titles: tuple[str, ...]
    body: str
    parts: Parts
    # A funded project's five-digit sector codes, read by the projects' rule; no value for every other kind.
    codes: tuple[str, ...] | None = None

    @property
    def head(self) -> tuple[str, ...]:
        return (self.title, *self.other_titles)


@dataclass(frozen=True)
class Kept:
    topics: tuple[Topic, ...]


@dataclass(frozen=True)
class SetAside:
    reason: str


@cache
def _pattern(phrase: str) -> re.Pattern[str]:
    # A letter or a digit is a word character that is not an underscore.
    return re.compile(rf"(?<![^\W_]){re.escape(form(phrase))}(?![^\W_])")


def holds(text: str, phrase: str) -> bool:
    # The text in its one form; the phrase as the list gives it.
    return _pattern(phrase).search(text) is not None


def read_topic_list(path: Path, named: tuple[str, ...]) -> TopicList:
    with path.open("rb") as file:
        listed = TopicList.model_validate(tomllib.load(file))
    if missing := sorted(set(named) - set(listed.topics)):
        raise ValueError(f"the watch list names topics that are not on the topic list: {', '.join(missing)}")
    return listed


class _Code(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str
    name: str


class _Sectors(BaseModel):
    # IATI's sector list as IATI publishes it; only each code and its name are read.
    model_config = ConfigDict(frozen=True)

    data: tuple[_Code, ...]


def read_sectors(path: Path) -> dict[str, str]:
    return {each.code: each.name for each in _Sectors.model_validate_json(path.read_bytes()).data}


def _cancel(listed: TopicList, text: str) -> str:
    for name in listed.cancelling_names:
        text = text.replace(form(name), " ")
    return text


def _near(every: tuple[Phrase, ...], body: str) -> set[str]:
    # Each match of a phrase that is not weak, with its place in the body.
    found = [
        (match.start(), match.end(), phrase)
        for phrase in every
        if not phrase.weak
        for match in _pattern(phrase.text).finditer(body)
    ]
    # One mention is one phrase: a match inside a longer match is part of that mention, not a mention of its own.
    at = sorted(
        (
            (len(body[:start].split()), start, end, phrase)
            for start, end, phrase in found
            if not any(s <= start and end <= e and e - s > end - start for s, e, _ in found)
        ),
        key=lambda place: place[0],
    )
    named: set[str] = set()
    for index, (words, start, end, phrase) in enumerate(at):
        for later, other_start, other_end, other in at[index + 1 :]:
            if later - words > NEAR:
                break
            apart = other_end <= start or other_start >= end
            if apart and form(other.text) != form(phrase.text):
                named |= {phrase.topic, other.topic}
    return named


def _head(listed: TopicList, every: tuple[Phrase, ...], subject: Subject) -> set[str] | SetAside:
    # The head's topics, never empty, or what the titles gave instead.
    raw = form(" | ".join(subject.head))
    cancelled = _cancel(listed, raw)
    found = [phrase for phrase in every if holds(cancelled, phrase.text)]
    if not found:
        inside = sorted({phrase.text for phrase in every if holds(raw, phrase.text)})
        if not inside:
            return SetAside(reason=no_title_match(subject.parts))
        cancelling = ", ".join(name for name in listed.cancelling_names if form(name) in raw)
        return SetAside(reason=f"the only match ({', '.join(inside)}) was inside a name that cancels: {cancelling}")
    title = form(subject.title)
    sectors = [word for word in listed.other_sectors if holds(title, word)]
    # The cancelling names are taken out of the title only when it names another sector.
    if sectors and not any(holds(clean, phrase.text) for clean in [_cancel(listed, title)] for phrase in every):
        matched = ", ".join(sorted({phrase.text for phrase in found}))
        return SetAside(reason=f"title names another sector ({', '.join(sectors)}); matched only on: {matched}")
    return {phrase.topic for phrase in found}


def _project(listed: TopicList, every: tuple[Phrase, ...], subject: Subject, codes: tuple[str, ...]) -> set[str] | str:
    # A funded project's topics, or the reason it has none: its descriptions are read whole, not by nearness.
    head_raw, body_raw = form(" | ".join(subject.head)), form(subject.body)
    head_clean, body_clean = _cancel(listed, head_raw), _cancel(listed, body_raw)
    head = [phrase for phrase in every if holds(head_clean, phrase.text)]
    body = [phrase for phrase in every if holds(body_clean, phrase.text)]
    if not head and not body:
        inside = sorted({
            phrase.text for phrase in every if holds(head_raw, phrase.text) or holds(body_raw, phrase.text)
        })
        if not inside:
            return f"{no_title_match(subject.parts)} or the {subject.parts.body}"
        cancelling = ", ".join(name for name in listed.cancelling_names if form(name) in head_raw + body_raw)
        return f"the only match ({', '.join(inside)}) was inside a name that cancels: {cancelling}"
    strong = {form(phrase.text) for phrase in body if not phrase.weak}
    general = {form(word) for word in listed.general_words}
    # A project coded only in other sectors needs a second phrase beside a general word its head does not hold.
    other = bool(codes) and not any(code.startswith(tuple(listed.field_prefixes)) for code in codes)
    named = {phrase.topic for phrase in head}
    dropped: set[str] = set()
    for phrase in body:
        if phrase.weak and not (strong or head):
            dropped.add(f"'{phrase.text}' is a weak phrase with no field phrase beside it")
        elif other and not head and form(phrase.text) in general and len(strong) < 2:
            dropped.add(f"'{phrase.text}' is a general word, alone, on a project coded {codes[0]}")
        else:
            named.add(phrase.topic)
    if not named:
        return "; ".join(sorted(dropped))
    # A title that names another sector cancels the match unless the title itself holds a phrase.
    title = form(subject.title)
    sectors = [word for word in listed.other_sectors if holds(title, word)]
    if sectors and not any(holds(title, phrase.text) for phrase in every):
        matched = ", ".join(sorted({phrase.text for phrase in head + body}))
        return f"title names another sector ({', '.join(sectors)}); matched only on: {matched}"
    return named


def grade(listed: TopicList, title: str, descriptions: tuple[str, ...]) -> Grade:
    # Sure when a phrase stands in the title or two different strong phrases stand in the title and descriptions.
    every = listed.phrases()
    text = form(" ".join((title, *descriptions)))
    strong = {form(phrase.text) for phrase in every if not phrase.weak and holds(text, phrase.text)}
    return "sure" if any(holds(form(title), phrase.text) for phrase in every) or len(strong) >= 2 else "likely"


def check(listed: TopicList, subject: Subject, own: tuple[str, ...]) -> Kept | SetAside:
    every = listed.phrases()
    if subject.codes is not None:
        match _project(listed, every, subject, subject.codes):
            case str() as reason if not own:
                return SetAside(reason=reason)
            case str():
                named = set(own)
            case set() as found:
                named = found | set(own)
        return Kept(
            topics=tuple(Topic(name=name, mark=entry.mark) for name, entry in listed.topics.items() if name in named)
        )
    named = _near(every, _cancel(listed, form(subject.body))) | set(own)
    match _head(listed, every, subject):
        case SetAside(reason=titles) if not named:
            return SetAside(reason=f"{titles}; {not_near(subject.parts)}")
        case SetAside():
            pass
        case set() as found:
            named |= found
    return Kept(
        topics=tuple(Topic(name=name, mark=entry.mark) for name, entry in listed.topics.items() if name in named)
    )
