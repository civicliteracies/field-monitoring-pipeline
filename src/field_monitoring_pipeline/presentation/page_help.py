"""What the words the dashboard shows mean: the help panel, and the meaning shown for a word a reader points at.

Each meaning is written once, here, from what the code does: a call's states by the days the page reads them from,
a type by the reading's instructions, a log status by the row the run writes, and a topic by the topic check's own
rule, its examples and note taken from the list. A held document's status has the meaning of its word and names the run that
read it. The numbers in the help, the days of a deadline mark and of a new report and the distance the topic check
reads, come from the values the page and the check use. Two meanings for one word stop the build with the word named.
A topic's meaning is kept apart from the other words', by the words the topic is shown by, so a topic a card keeps
that is no longer on the list, shown by its key, has none.
"""

from typing import TypedDict, get_args

from field_monitoring_pipeline.data.models import CallType, ReportType
from field_monitoring_pipeline.data.reports import NAMES
from field_monitoring_pipeline.data.settings import TopicList
from field_monitoring_pipeline.data.store import held_status
from field_monitoring_pipeline.data.tags import NEAR_IN_WORDS
from field_monitoring_pipeline.presentation.groups import GROUP_ENTRIES, GROUPS, HELD, KINDS, PLAIN, SAVED, Group
from field_monitoring_pipeline.presentation.page_words import (
    COLOURS,
    FRESH,
    SOON,
    STATES,
    TYPE_NAMES,
    WINDOWS,
    WORDS,
    State,
    Style,
)
from field_monitoring_pipeline.presentation.write import CALL_LABELS, PUBLISHED, label


class Line(TypedDict):
    # A word as the page shows it, as a mark (in its style, or plain with none) or as a label, and what it means.
    word: str
    mark: bool
    style: Style | None
    meaning: str


class Part(TypedDict):
    name: str | None
    before: str | None
    lines: list[Line]
    after: str | None


class Section(TypedDict):
    name: str
    parts: list[Part]


class Help(TypedDict):
    title: str
    intro: str
    # What a deadline's count of days means, for the mark beside each deadline.
    days: str
    sections: list[Section]


CALL_TYPES: tuple[CallType, ...] = get_args(CallType.__value__)
REPORT_TYPES: tuple[ReportType, ...] = get_args(ReportType.__value__)
STATE_MEANINGS: dict[State, str] = {
    "open": "You can apply now, up to and including the deadline day. A call with no deadline stays open.",
    "forthcoming": "Announced, and not open yet.",
    "closed": "The deadline has passed.",
}
# The types whose name alone does not say what they are.
TYPE_MEANINGS: dict[CallType | ReportType, str] = {
    "call for papers": "An invitation to send a paper, an abstract or a session idea, for a conference, a journal or "
    "a book.",
    "project results report": "What one project or programme achieved.",
    "evaluation": "How well a project, programme or organisation did, and its impact.",
    "annual report": "One organisation's year.",
    "research or case study": "A study of a question, or of how one piece of work was done. Includes playbooks and "
    "field reports.",
}
# Each status word a row is written with, alone or for a held document, in the order the help gives them.
STATUS_MEANINGS = {
    "nothing new": "Checked. The source listed nothing new. A report that one of its projects links has its own "
    "row, as a download or a reading that failed does.",
    "successful": "Checked. Something new was found.",
    "saved": "A new item was found and kept, to be read.",
    "card written": "The item was read and its card made.",
    "record written": "The item was read and its record made.",
    "read": "A document we already had was read again for more items. The row says how many.",
    "edition carded": "The card for the event's current edition was made.",
    "set aside": "Not about any of our topics, so it was not read. The row says why.",
    "first answer": "The first reading of the item, kept as it came.",
    "second answer": "A second reading, asked for because the first had mistakes.",
    "ended": "The event is over, so it gets no card.",
    "no date stated": "No date is given that shows it is current, so it gets no card or record. The row says why.",
    "edition already carded": "This edition of the event already has a card.",
    "failed": "Could not be fetched or read. The row says why. It is tried again next time.",
    "turned away": "The reading service was busy. It waited a minute and tried once more.",
    "no text": "The reading came back empty.",
    "left out of the feed": "The card has a fault, so it is not shown until it is fixed. The row says why.",
    "no format stated": "The report's format cannot be told from the copy its text was read from. The row says why.",
}
CALL_FACT_MEANINGS = {
    "funder": "Who offers it. Marked when the call itself does not name them.",
    "opening": "The first day to apply.",
    "deadline": "The last day to apply.",
    "budget": "The money on offer.",
    "summary": "What the call is, in one or two sentences.",
    "eligibility": "Who may apply.",
    "area": "Where it applies.",
}
REPORT_FACT_MEANINGS = {
    "organisation": "Whose work it describes.",
    "audience": "The people or groups the work served.",
    "methodology": "How the work was done.",
    "results": "What the work achieved.",
    "duration": "How long, or when, the work ran.",
    "area": "Where the work took place.",
}
NEW = f"Published in the last {FRESH[0]} days."
# The tag after a report's type, which no label names.
FORMAT = (
    "The tag after a report's type is its format: the kind of copy its text was read from, a web page, a PDF, a Word "
    "file, a spreadsheet, a packed file, or the source's record of a call. A report found in a call has the call's. "
    f"When the format cannot be told from that copy, no tag is shown, the {WORDS['format']} filter offers "
    f'"{WORDS["not_stated"]}" for it, and the log says why.'
)
# What "not stated" means on a report card.
REPORT_NOT_STATED = "The report does not say."
# What a colour marks in the log, by group.
IN_THE_LOG: dict[Group, str] = {
    "errors": "an error",
    "results": "a result",
    "set aside": "set aside",
    "other": "other rows",
}
# Two of the words that count only in a title, as the help names them; both are weak words on the list.
TITLE_ONLY = ("accountability", "public procurement")


def _quoted(words: tuple[str, ...]) -> str:
    return ", ".join(f'"{word}"' for word in words)


def _listed(words: list[str], last: str) -> str:
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} {last} {words[-1]}"


def _a(word: str) -> str:
    return f"{'an' if word[0] in 'aeiou' else 'a'} {word}"


def topic_meaning(key: str, listed: TopicList) -> str:
    # The topic check's rule for a call or a report, as `tags.py` applies it: a topic its source names; any of its
    # phrases in a title, its name as the list writes it unless it is never matched alone; or one of its phrases that
    # counts in the text, within the distance of a different one. The other sector and cancelling names are said once,
    # for every topic.
    entry = listed.topics[key]
    phrases = [phrase for phrase in listed.phrases() if phrase.topic == key]
    named = tuple(name.replace("-", " ") for name in listed.named(key))
    title = f"a phrase such as {_quoted((*named, *entry.examples))}"
    if any(not phrase.weak for phrase in phrases):
        text = (
            f", or when the text has one of its phrases within {NEAR_IN_WORDS} words of a different phrase of the topic"
            " list, neither of them a word that counts only in a title"
        )
        rule = f"Given when the source names it, when a title has {title}{text}."
    else:
        rule = f"Given when the source names it or when a title has {title}."
    return f"{entry.note} {rule}" if entry.note else rule


def status_meaning(status: str) -> str:
    # A held document's status is its word for a kind: the word's meaning, and the run that read it.
    for word in HELD:
        for kind in KINDS:
            if status == held_status(word, kind):
                return f"{STATUS_MEANINGS[word]} From the {kind} run."
    return STATUS_MEANINGS["saved" if status in SAVED else status]


def merged(*tables: dict[str, str]) -> dict[str, str]:
    # The tables as one, refused when two give a meaning to one word.
    meant: dict[str, str] = {}
    for table in tables:
        if shared := sorted(meant.keys() & table.keys()):
            raise ValueError(f"the dashboard gives two meanings to: {', '.join(shared)}")
        meant |= table
    return meant


def meanings() -> dict[str, str]:
    # Each word a reader can point at, other than a topic, as the page shows it in small letters, with its meaning.
    # Every type is a word a reader can point at, with a meaning or none.
    # Every status the log can hold: the words of its groups.
    statuses = {word for words in GROUPS.values() for word in words}
    meant = merged(
        {state["name"].lower(): STATE_MEANINGS[state["key"]] for state in STATES},
        {name.lower(): TYPE_MEANINGS.get(kind, "") for kind, name in TYPE_NAMES.items()},
        {WORDS["new"].lower(): NEW},
        {status: status_meaning(status) for status in sorted(statuses)},
    )
    return {word: meaning for word, meaning in meant.items() if meaning}


def topic_meanings(listed: TopicList) -> dict[str, str]:
    # Each topic on the list by the words the page shows it by, as the list writes them, with its meaning. Two topics
    # shown by the same words, in any letters, stop the build.
    merged(*({entry.shown.lower(): key} for key, entry in listed.topics.items()))
    return {entry.shown: topic_meaning(key, listed) for key, entry in listed.topics.items()}


def _mark(word: str, style: Style | None, meaning: str) -> Line:
    return {"word": word, "mark": True, "style": style, "meaning": meaning}


def _label(word: str, meaning: str) -> Line:
    return {"word": word, "mark": False, "style": None, "meaning": meaning}


def _part(lines: list[Line], name: str | None = None, before: str | None = None, after: str | None = None) -> Part:
    return {"name": name, "before": before, "lines": lines, "after": after}


def _colour(style: Style) -> str:
    # What a colour marks: the calls in its state, the deadlines and reports its days mark, and the log's rows.
    said = [f"{_a(state['name'].lower())} call." for state in STATES if state["style"] == style]
    said += [f"A deadline within {days} days." for days, marked in SOON if marked == style]
    said += [f"A report from the last {FRESH[0]} days."] if FRESH[1] == style else []
    said += [f"In the log: {IN_THE_LOG[entry['key']]}." for entry in GROUP_ENTRIES if entry["style"] == style]
    return label(" ".join(said))


def days_meaning() -> str:
    marks = " ".join(f"{COLOURS[style]}: {days} or fewer." for days, style in SOON)
    return f"Days until the deadline. {marks}"


def days_sample() -> int:
    # A count of days the last window alone marks, as the help shows it.
    return (SOON[-2][0] + SOON[-1][0]) // 2


def _colours() -> Section:
    lines = [_mark(name, style, _colour(style)) for style, name in COLOURS.items()]
    plain = _mark("Plain", None, f"A label: a type, a format, a topic, or days until a deadline beyond {SOON[-1][0]}.")
    before = "Every tag also shows its word. The colour is only a quick hint."
    return {"name": "Colours", "parts": [_part([*lines, plain], before=before)]}


def _calls() -> Section:
    states = [_mark(state["name"], state["style"], STATE_MEANINGS[state["key"]]) for state in STATES]
    days = _mark(f"{days_sample()} {WORDS['days']}", SOON[-1][1], days_meaning())
    meant = [_mark(TYPE_NAMES[kind], None, TYPE_MEANINGS[kind]) for kind in CALL_TYPES if kind in TYPE_MEANINGS]
    others = [TYPE_NAMES[kind].lower() for kind in CALL_TYPES if kind not in TYPE_MEANINGS]
    facts = [_label(CALL_LABELS[name], meaning) for name, meaning in CALL_FACT_MEANINGS.items()]
    card = [*facts, _label(WORDS["not_stated"], "The call does not say.")]
    after = "Open a card to see the sentence each fact came from."
    return {
        "name": "Calls",
        "parts": [
            _part([*states, days, *meant], after=f"The other types are: {_listed(others, 'or')}."),
            _part(card, name="On a call card", after=after),
        ],
    }


def _reports() -> Section:
    types = [_mark(TYPE_NAMES[kind], None, TYPE_MEANINGS[kind]) for kind in REPORT_TYPES]
    facts = [_label(label(NAMES[name]), meaning) for name, meaning in REPORT_FACT_MEANINGS.items()]
    card = [_label(PUBLISHED, "The day it was published."), *facts, _label(WORDS["not_stated"], REPORT_NOT_STATED)]
    after = "Open a card to see the sentence each fact came from."
    return {
        "name": "Reports",
        "parts": [
            _part([_mark(WORDS["new"], FRESH[1], NEW), *types], after=FORMAT),
            _part(card, name="On a report card", after=after),
        ],
    }


def _topics(listed: TopicList) -> Section:
    said = [
        (
            f"What a call or report is about, from the topic list of CLI. Some words count only in a title, such as "
            f"{_quoted(TITLE_ONLY)}."
        )
    ]
    # A rule the list gives no word for is not said.
    if other := listed.other_sectors[:1]:
        said.append(
            f"A title that names another sector, such as {_quoted(other)}, gives no topic unless it has a "
            "phrase of the list."
        )
    if cancelling := listed.cancelling_names[:1]:
        said.append(f"A phrase inside a name such as {_quoted(cancelling)} does not count.")
    before = " ".join(said)
    lines = [_mark(entry.shown, None, topic_meaning(key, listed)) for key, entry in listed.topics.items()]
    return {"name": "Topics", "parts": [_part(lines, before=before)]}


def _log() -> Section:
    before = f"Each card is one run: one collection of {_listed(list(KINDS), 'or')}. Each row is one source or item."
    parts = [
        _part(
            [
                _mark(label(word), entry["style"], meaning)
                for word, meaning in STATUS_MEANINGS.items()
                if word in PLAIN[entry["key"]]
            ],
            name=entry["name"],
        )
        for entry in GROUP_ENTRIES
    ]
    parts[0]["before"] = before
    return {"name": "Log", "parts": parts}


def _filters() -> Section:
    w = WORDS
    shown = [entry["name"].lower() for entry in GROUP_ENTRIES if entry["tile"]]
    lines = [
        _label(f"{w['status']}, {w['type']}, {w['topic']}, {w['funder']}", "Shows only the calls with that choice."),
        _label(w["deadline"], f"Calls closing {_listed([name.lower() for _, name in WINDOWS], 'or')}."),
        _label(w["budget"], "Calls that state a budget, or do not."),
        _label(
            f"{w['type']}, {w['organisation']}, {w['topic']}, {w['year_published']}, {w['format']}",
            "Shows only the reports with that choice.",
        ),
        _label(w["show"], f"In the log: only the {_listed(shown, 'or')} rows."),
        _label(w["item"], f'In the log: only the rows of one item. Set from "{w["log_rows"]}" on a card.'),
    ]
    before = (
        f'Each choice shows its count, such as "{w["choice"].format(STATES[0]["name"], 4)}". Filters work with the '
        "search. "
        f'"{w["clear_filters"]}" resets them.'
    )
    return {"name": "Filters", "parts": [_part(lines, before=before)]}


def help_panel(listed: TopicList) -> Help:
    return {
        "title": "What the words and colours mean",
        "intro": "Point at or tap a word with a dotted line to see what it means.",
        "days": days_meaning(),
        "sections": [_colours(), _calls(), _reports(), _topics(listed), _log(), _filters()],
    }
