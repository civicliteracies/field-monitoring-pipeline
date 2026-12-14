"""The groups the log's rows show under: errors, results, set aside, or other, which shows only under everything.

Each group is given by the status words `store.py` and `layout.py` define. A held document's status has the group of
its word, and a held document read is a result. A status in no group stops the build with the status named.
"""

from typing import Literal, TypedDict, get_args

from field_monitoring_pipeline.data.layout import SavedWord, Written
from field_monitoring_pipeline.data.models import Kind
from field_monitoring_pipeline.data.store import (
    AnswerWord,
    HeldStatusWord,
    HeldWord,
    LeftOut,
    NoFormat,
    NoText,
    TurnedAway,
    held_status,
)
from field_monitoring_pipeline.presentation.page_words import Style

type Group = Literal["errors", "results", "set aside", "other"]

KINDS: tuple[Kind, ...] = get_args(Kind.__value__)
SAVED: tuple[SavedWord, ...] = get_args(SavedWord.__value__)
WRITTEN: tuple[Written, ...] = get_args(Written.__value__)
ANSWERS: tuple[AnswerWord, ...] = get_args(AnswerWord.__value__)
TURNED_AWAY: tuple[TurnedAway, ...] = get_args(TurnedAway.__value__)
NO_TEXT: tuple[NoText, ...] = get_args(NoText.__value__)
LEFT_OUT: tuple[LeftOut, ...] = get_args(LeftOut.__value__)
NO_FORMAT: tuple[NoFormat, ...] = get_args(NoFormat.__value__)
HELD_WORDS: tuple[HeldWord, ...] = get_args(HeldWord.__value__)
# Every word a held document's status can carry: the words `held_status` takes, by the types it is made of.
HELD: tuple[HeldStatusWord, ...] = (*ANSWERS, *TURNED_AWAY, *NO_TEXT, *HELD_WORDS)
# The held words that are a result though no row holds them alone.
HELD_RESULTS: tuple[HeldWord, ...] = ("read",)
# Each group's words, a held word among them; a held document's status has the group of its word.
PLAIN: dict[Group, frozenset[str]] = {
    "errors": frozenset({"failed", *TURNED_AWAY, *NO_TEXT, *LEFT_OUT, *NO_FORMAT}),
    "results": frozenset({*SAVED, *WRITTEN, "edition carded", "successful", *HELD_RESULTS}),
    "set aside": frozenset({"set aside"}),
    "other": frozenset({"nothing new", *ANSWERS, "ended", "no date stated", "edition already carded"}),
}
GROUPS: dict[Group, frozenset[str]] = {
    name: (words - set(HELD_RESULTS)) | {held_status(word, kind) for word in HELD if word in words for kind in KINDS}
    for name, words in PLAIN.items()
}


class GroupEntry(TypedDict):
    # A group: its name, the words for one of its rows and for any other number, the style of its marks, and whether
    # it has its own filter and tile.
    key: Group
    name: str
    one: str
    many: str
    style: Style
    tile: bool


GROUP_ENTRIES: list[GroupEntry] = [
    {"key": "errors", "name": "Errors", "one": "error", "many": "errors", "style": "er", "tile": True},
    {"key": "results", "name": "Results", "one": "result", "many": "results", "style": "ok", "tile": True},
    {"key": "set aside", "name": "Set aside", "one": "set aside", "many": "set aside", "style": "wa", "tile": True},
    {"key": "other", "name": "Other", "one": "other", "many": "other", "style": "mu", "tile": False},
]


def group(status: str) -> Group:
    for name, words in GROUPS.items():
        if status in words:
            return name
    message = f"The log's status {status!r} has no group on the dashboard."
    raise ValueError(message)
