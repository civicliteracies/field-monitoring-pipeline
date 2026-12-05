"""Read one item's text with the model, the same way for every kind.

Holds what every kind's reader needs: the quote check, the request,
the one command line and its flags, the several lines of a held document's answer, and the two tries. A
kind's reader gives a Prepared: the text, the name of its instructions, the words that open a second try,
its function from a reply to an answer, and, for a held document whose reading stopped, the answers the
log already holds. An answer is usable, with what it gives, or refused, with its problems. A held
document's answer gives one item per command line, or none for the one line that says none; a line that
cannot be read is a problem naming its number, and the other lines stand. The loop asks, hands each answer
on as it arrives, and asks once more, in the same conversation, when the first answer cannot be used, has
a line that cannot be read, or quotes a sentence that is not in the text. An answer the log already holds
stands in place of its request. It keeps the second answer when that can be used, unless the second lost a
line and the first lost none; keeps a usable first answer when the second is refused; and fails only when
both are refused. A text that holds the line closing it, or a command line, is refused before any request.
A request the model service turns away for too many requests is written in the log as `turned away` and
sent once more, the same, after one full minute; turned away again, or for any other reason, it is raised as
it is. A reply with no text is written in the log as `no text`, naming what it lacked, and is an empty answer.
"""

import json
import re
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from typing import Literal, TypedDict

import httpx2
from pydantic import ValidationError

from field_monitoring_pipeline.data.fetch import tidy
from field_monitoring_pipeline.data.models import Opening, Period, Quoted, Topic
from field_monitoring_pipeline.data.store import AnswerWord, NoText, RequestWord, Saved, TurnedAway, reason_of
from field_monitoring_pipeline.data.tags import Parts, Subject

MODEL = "gemini-3.5-flash-lite"
ADDRESS = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
COMMAND = "fieldbook"
BEGIN = "-----BEGIN SOURCE TEXT-----"
END = "-----END SOURCE TEXT-----"
AGAIN = "This answer cannot be used as it is. Write the one command line again, with each problem below put right:"
AGAIN_LINES = "This answer cannot be used as it is. Write every command line again, with each problem below put right:"
# The one line of a held document's answer that says it names no item.
NONE = "--none"
FIRST_ANSWER: AnswerWord = "first answer"
SECOND_ANSWER: AnswerWord = "second answer"
TURNED_AWAY: TurnedAway = "turned away"
NO_TEXT: NoText = "no text"
TOO_MANY_REQUESTS = 429
MINUTE = 60.0
_FLAG = re.compile(r"\s*--([a-z-]+)\s*")


class Message(TypedDict):
    role: Literal["user", "assistant"]
    content: str


@dataclass(frozen=True)
class Usable[R]:
    """An answer that can be used: what it gives, its notes, the sentences it quotes that are not in the text."""

    record: R
    notes: list[str]
    misses: list[str]
    # A held document's lines that could not be read; an own item's answer is one line, so it has none.
    unread: list[str] = field(default_factory=list[str])


@dataclass(frozen=True)
class Refused:
    """An answer that cannot be read at all, with each problem it has."""

    problems: list[str]


type Answer[R] = Usable[R] | Refused


@dataclass(frozen=True)
class Found[R]:
    """One item found in a held document: what the topic check reads of it, its record once it has topics, its notes."""

    # Its order in the answer: the number of its line among the answer's command lines.
    order: int
    subject: Subject
    record: Callable[[Saved, tuple[Topic, ...]], R]
    notes: list[str]


@dataclass(frozen=True)
class Prepared[R]:
    text: str
    instructions: str
    again: str
    use: Callable[[str], Answer[R]]
    # The answers the log already holds for a held document whose reading stopped; an own item gives none.
    earlier: tuple[str, ...] = ()


def found(quote: object, words: str) -> bool:
    # A value that is not text (no quote given, a number, an object) is not found;
    # the template then refuses the record, because its fields hold only text.
    # A quote with no words is not a sentence, so it is not found either.
    return isinstance(quote, str) and bool(tidy(quote)) and tidy(quote) in words


def _post(messages: list[Message], key: str, client: httpx2.Client) -> httpx2.Response:
    body = {"model": MODEL, "messages": messages}
    return client.post(ADDRESS, json=body, headers={"Authorization": f"Bearer {key}"}, timeout=180)


def ask(
    messages: list[Message],
    key: str,
    client: httpx2.Client,
    keep: Callable[[RequestWord, str], None],
    wait: Callable[[float], None],
) -> str:
    response = _post(messages, key, client)
    # The free service counts requests by the minute, so a request turned away for too many is sent once more, the
    # same request, after a full minute; turned away again, the limit is longer than a minute, and it is raised.
    if response.status_code == TOO_MANY_REQUESTS:
        try:
            response.raise_for_status()
        except httpx2.HTTPStatusError as error:
            keep(TURNED_AWAY, reason_of(error))
        wait(MINUTE)
        response = _post(messages, key, client)
    choices = response.raise_for_status().json()["choices"]
    # A reply with no text is an empty answer, and its row says what the reply lacked.
    if not choices:
        keep(NO_TEXT, "the reply held no choice")
        return ""
    content = choices[0]["message"].get("content")
    if not content:
        keep(NO_TEXT, "the reply's message held no text")
        return ""
    return content


def _lines(reply: str) -> list[str]:
    return [each for each in map(str.strip, reply.splitlines()) if each.startswith(COMMAND + " ")]


def line(reply: str) -> str:
    lines = _lines(reply)
    if len(lines) != 1:
        raise ValueError(f"the answer must hold exactly one line beginning with {COMMAND}; it holds {len(lines)}")
    return lines[0]


def refusals(error: ValidationError) -> list[str]:
    return [f"{'.'.join(map(str, problem['loc']))}: {problem['msg']}" for problem in error.errors()]


def answered[R](use: Callable[[], Usable[R]]) -> Answer[R]:
    # A kind's reading of one answer: what it gives, or refused with the problems the reading raised.
    try:
        return use()
    except ValidationError as error:
        return Refused(refusals(error))
    except ValueError as error:
        return Refused([str(error)])


def several[R](one: Callable[[int, str], tuple[Found[R], list[str]]], reply: str) -> Answer[list[Found[R]]]:
    # Given the kind's function from a line's number and the line to its item and its sentences not found.
    lines = _lines(reply)
    if [each.split() for each in lines] == [[COMMAND, NONE]]:
        return Usable(record=[], notes=[], misses=[])
    items: list[Found[R]] = []
    misses: list[str] = []
    unread: list[str] = []
    for number, each in enumerate(lines, 1):
        try:
            item, missed = one(number, each)
        except ValidationError as error:
            unread += [f"line {number}: {refusal}" for refusal in refusals(error)]
        except ValueError as error:
            unread.append(f"line {number}: {error}")
        else:
            items.append(item)
            misses += [f"line {number}: {problem}" for problem in missed]
    if not items:
        return Refused(unread or [f"the answer must hold a line beginning with {COMMAND} for each item; it holds none"])
    return Usable(record=items, notes=[], misses=misses, unread=unread)


def prepare_found[R](
    text: str, earlier: tuple[str, ...], instructions: str, one: Callable[[str, int, str], tuple[Found[R], list[str]]]
) -> Prepared[list[Found[R]]]:
    # The items of one kind that a document of another kind names, one per command line of the answer; the kind gives
    # its instructions and its function from the document's words, a line's number and the line to its item.
    return Prepared(
        text=text,
        instructions=instructions,
        again=AGAIN_LINES,
        use=partial(several, partial(one, tidy(text))),
        earlier=earlier,
    )


def flags(command: str, *, alone: frozenset[str], quoted: frozenset[str]) -> dict[str, object]:
    given: dict[str, object] = {}
    at = len(COMMAND)
    while at < len(command):
        flag = _FLAG.match(command, at)
        if flag is None:
            raise ValueError("a flag is expected after each value")
        name, at = flag[1], flag.end()
        if name in given:
            raise ValueError(f"--{name} is given twice")
        if name in alone:
            given[name] = ""
        elif name in quoted:
            given[name], at = json.JSONDecoder().raw_decode(command, at)
        else:
            raise ValueError(f"--{name} is not a flag the instructions offer")
    return given


# The reasons a note gives, the same for every kind; the noun names the text that was searched.
MARKED_NOT_STATED = "empty, because the model marked it not stated"
NOT_MENTIONED = "empty, because the model's answer did not mention it"


def not_found(label: str, noun: str, quote: str) -> str:
    return f"{label}: this sentence was not found in the {noun}: {quote}"


def fact_notes(
    names: Mapping[str, str],
    facts: Mapping[str, Quoted | Period | Opening | None],
    given: Mapping[str, object],
    noun: str,
) -> list[str]:
    # One note for each fact whose sentence was not found, and for each fact left empty and why, in the
    # order of the names; the noun names the text that was searched.
    notes: list[str] = []
    for name, label in names.items():
        box = facts[name]
        if box is not None and not box.found:
            notes.append(not_found(label, noun, box.quote))
        elif box is None and f"{name}-not-stated" in given:
            notes.append(f"{label}: {MARKED_NOT_STATED}")
        elif box is None:
            notes.append(f"{label}: {NOT_MENTIONED}")
    return notes


def miss(flag: str) -> str:
    # What a second try is told of a sentence it quoted that is not in the text.
    return f"--{flag}: the sentence must be in the text word for word"


def sentence_misses(facts: Mapping[str, Quoted | Period | Opening | None]) -> list[str]:
    # What a second try is told of each fact whose quoted sentence is not in the text, named by the flag it wrote.
    return [miss(f"{name}-quote") for name, box in facts.items() if box is not None and not box.found]


def pair(given: dict[str, object], name: str, words: str) -> dict[str, object] | None:
    if name not in given:
        return None
    quote = given.get(f"{name}-quote")
    return {"value": given[name], "quote": quote, "found": found(quote, words)}


def dated(given: dict[str, object], name: str, words: str) -> dict[str, object] | None:
    # A date with its sentence: the same box as a value's, its value named as the date.
    if (box := pair(given, name, words)) is None:
        return None
    return {"date": box["value"], "quote": box["quote"], "found": box["found"]}


# What the topic check reads of an item found in a held document, and the text its notes say was searched.
FOUND_PARTS = Parts(head="title", body="quoted sentences")
FOUND_IN = "document it was found in"


def found_title(given: Mapping[str, object], kind: str) -> str:
    # A found item's title is its line's, since the document gives none of its own.
    title = given.get("title")
    if not isinstance(title, str) or not tidy(title):
        raise ValueError(f"--title must give the {kind}'s title")
    return tidy(title)


def found_line[R](
    order: int,
    title: str,
    facts: Mapping[str, Quoted | Period | Opening | None],
    record: Callable[[Saved, tuple[Topic, ...]], R],
    notes: list[str],
) -> tuple[Found[R], list[str]]:
    # A found item is checked on its line's title, and on the sentences its line quotes, in the facts' order, as its
    # body; it is given back with its sentences not found.
    body = " ".join(box.quote for box in facts.values() if box is not None)
    item = Found(
        order=order,
        subject=Subject(title=title, other_titles=(), body=body, parts=FOUND_PARTS),
        record=record,
        notes=notes,
    )
    return item, sentence_misses(facts)


def _problems[R](answer: Answer[R]) -> list[str]:
    match answer:
        case Usable():
            return [*answer.unread, *answer.misses]
        case Refused():
            return answer.problems


def read[R](
    reading: Prepared[R],
    key: str,
    client: httpx2.Client,
    keep: Callable[[RequestWord, str], None],
    wait: Callable[[float], None] = time.sleep,
) -> tuple[R, list[str]]:
    # A text that holds the line closing it, or a line the parser takes for a command, could write the answer's
    # lines itself, so it is not sent.
    if END in reading.text:
        raise ValueError(f"the text holds the line that closes it, {END}, so it is not read")
    if commands := _lines(reading.text):
        raise ValueError(f"the text holds a command line, {commands[0]!r}, so it is not read")
    instructions = (Path(__file__).parent / "instructions" / f"{reading.instructions}.md").read_text(encoding="utf-8")
    messages: list[Message] = [{"role": "user", "content": f"{instructions}\n{BEGIN}\n{reading.text}\n{END}"}]
    # An answer the log already holds stands in place of a request; only an answer asked for is handed on.
    earlier = iter(reading.earlier)
    reply = next(earlier, None)
    if reply is None:
        reply = ask(messages, key, client, keep, wait)
        keep(FIRST_ANSWER, reply)
    first = reading.use(reply)
    if isinstance(first, Usable) and not _problems(first):
        return first.record, first.notes
    noted = [f"{FIRST_ANSWER}: {problem}" for problem in _problems(first)]
    messages.extend([
        {"role": "assistant", "content": reply},
        {"role": "user", "content": "\n".join([reading.again, *_problems(first)])},
    ])
    again = next(earlier, None)
    if again is None:
        try:
            again = ask(messages, key, client, keep, wait)
        except Exception as error:
            error.add_note("; ".join(noted))
            raise
        keep(SECOND_ANSWER, again)
    second = reading.use(again)
    noted += [f"{SECOND_ANSWER}: {problem}" for problem in _problems(second)]
    # When the second lost a line and the first lost none, each of the first's items had an answer that could be used.
    if isinstance(second, Usable) and not (second.unread and isinstance(first, Usable) and not first.unread):
        return second.record, [*noted, *second.notes]
    if isinstance(first, Usable):
        return first.record, [*noted, *first.notes]
    raise ValueError("; ".join(noted))
