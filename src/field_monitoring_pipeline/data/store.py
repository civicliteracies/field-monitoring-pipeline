"""Store what the run collected and wrote, under the data folder.

An item is a call, a report, a strategy, a funded project or an event, and each kind has its own word. Each
saved item has its web page as downloaded in its source's folder and, when the source gives one, the source's
record of it. Both are named by a code made from the item's identifier. A call's or an event's page ends in
`.html`; a report's or a strategy's download ends in the kind of file its first bytes show; a file that is
none of these kinds, such as an image, ends in `.html`. Its record ends in the form it came in. A funded
project has no page: its stored copy is IATI's record of it, ending in `.xml`. A report a project links has
IATI's record of the document beside its file, ending in `.iati.json`. A saved item's row holds its kind's
saved word, so a kind's run finds only its own items. A saved item is given back as its record, or as its page
when it has no record. Each item read has a card in its kind's folder, or for a strategy or a funded project
the record of what was read from it and nothing below, one folder for all sources, and for funded projects one
for each source, the file named by the day it was saved, its title and the first ten characters of the code of
its card key, which is the item's identifier, or, for an edition of a page that shows one event at a time, the
page's address and the edition's start date. One log beside the folders has a row for each item the run tried,
saved or failed; for each answer the model gave while reading an item, first or second, with the answer as it
came; for each request the model service turned away for too many requests, with the reason; for each reply
with no text, naming what it lacked; and for each item checked, set aside, card written, record written or
failed, or, for an event, ended, no date stated, or its edition carded now or before, or, for a funded
project, no date stated. A document already held, read once more for a later kind, has the same rows, each
naming that kind: its answers, then read or failed; an item found in it has its document's identifier, the
kind and its order, and its own rows, as an item does. It also has a row for each source, which says how the
run ended for it, and a row for each card the feed could not read back, which was left out of the feed. Every
row's reason for an error is written by one function, the error's type first and each note on its own line.
What a step produced is written before the row that says the step is done. The feed, built from the cards,
sits beside them and is written again on every run that reaches its end. A card's day is read back from its
file name. An item counts as stored once it has its kind's saved row, and as read once it has its card or
record, or a set aside row; an event also once it has an ended, no date stated, edition carded or edition
already carded row, and a funded project once it has a no date stated row.
"""

import csv
import datetime as dt
import io
import json
import re
import traceback
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Literal, NewType, get_args, overload

from field_monitoring_pipeline.data.fetch import JSON, Fetched, Form, NoRecord, Posted, code
from field_monitoring_pipeline.data.models import Document, Held, Kind, Paged

FORMS: tuple[Form, ...] = get_args(Form.__value__)

COLUMNS = ("code", "source", "identifier", "title", "link", "fetched", "status", "reason")
SHORT_TITLE = 60
SHORT_CODE = 10
# The word a saved item's row holds, one for each kind.
type SavedWord = Literal["saved", "report saved", "strategy saved", "project saved", "event saved"]
type Status = SavedWord | Literal["failed"]
# The word a read item's row holds: a card for a call, a report or an event, a record for a strategy or a funded
# project.
type Written = Literal["card written", "record written"]
# The same, as the run's printed lines count it.
type Printed = Literal["cards written", "records written"]
# The rows that say an item was read with no file written: set aside by the topic check; for an event, ended,
# with no start date stated, or, for a page that shows one event at a time, its edition carded by this reading
# or by an earlier one; for a funded project, giving no end and no start within the 24 months.
type Finished = Literal["set aside", "ended", "no date stated", "edition carded", "edition already carded"]
type Reading = Written | Literal["failed"] | Finished
type AnswerWord = Literal["first answer", "second answer"]
# The rows a request writes beside its answers: one turned away for too many requests, and a reply with no text.
type TurnedAway = Literal["turned away"]
type NoText = Literal["no text"]
type RequestWord = AnswerWord | TurnedAway | NoText
type Outcome = Literal["successful", "failed", "nothing new"]
type LeftOut = Literal["left out of the feed"]
type HeldWord = Literal["read", "failed"]
# A held document's status: its word and the kind it was read for, written as "<word> for <kind>" by _for alone.
HeldStatus = NewType("HeldStatus", str)
type Row = tuple[str, str, str, str, str, str, Status | Reading | RequestWord | Outcome | LeftOut | HeldStatus, str]


@dataclass(frozen=True)
class Saved:
    source: str
    identifier: str
    title: str
    link: str
    day: dt.date


@dataclass(frozen=True)
class Layout:
    """A kind's data.

    The word its saved items' rows hold, the kinds its run saves items as, the kinds whose documents its run
    reads once more, what a read item of the kind leaves, a card or a record: the word its row holds and the
    word the printed lines count, the word for one item of the kind, whether its files sit in one folder per
    source, and the ends with no file that its run's printed line counts beside the items set aside.
    """

    saved: SavedWord
    saves: tuple[Kind, ...]
    holds: tuple[Held, ...]
    written: Written
    printed: Printed
    one: str
    by_source: bool
    ends: tuple[Finished, ...] = ()


def layout(kind: Kind) -> Layout:
    match kind:
        case "calls":
            return Layout("saved", ("calls",), (), "card written", "cards written", "call", by_source=False)
        case "reports":
            held: tuple[Held, ...] = ("calls",)
            return Layout(
                "report saved", ("reports",), held, "card written", "cards written", "report", by_source=False
            )
        case "strategies":
            held = ("calls", "reports")
            return Layout(
                "strategy saved",
                ("strategies",),
                held,
                "record written",
                "records written",
                "strategy",
                by_source=False,
            )
        # A funder's projects pass the 1,000 entries a folder's web page lists, so each funder has its own folder;
        # its run also saves the reports its projects link.
        case "projects":
            held = ("calls", "reports", "strategies")
            return Layout(
                "project saved",
                ("projects", "reports"),
                held,
                "record written",
                "records written",
                "project",
                by_source=True,
                ends=("no date stated",),
            )
        case "events":
            held = ("calls", "reports", "strategies")
            ends: tuple[Finished, ...] = ("ended", "no date stated", "edition already carded")
            return Layout(
                "event saved", ("events",), held, "card written", "cards written", "event", by_source=False, ends=ends
            )


def counted(number: int, one: str, many: str) -> str:
    # A count as the printed lines and the run rows give it: one item in the singular, any other number in the plural.
    return f"{number} {one if number == 1 else many}"


# The suffix of IATI's record of a document a project links, saved beside the document.
LINKED = "iati.json"


# The kind of file a download is, which its stored name ends with. An old Word or Excel file shares one
# opening, and every old file met on the real sources was a Word file; a packed file holding neither a Word
# document nor a workbook stays a packed file.
type FileType = Literal["html", "pdf", "docx", "xlsx", "doc", "zip"]
FILE_TYPES: tuple[FileType, ...] = get_args(FileType.__value__)


@dataclass(frozen=True)
class Downloaded:
    type: FileType
    content: bytes
    # IATI's record of the document, kept beside the file of a report a project links.
    linked: Document | None


def file_type(content: bytes) -> FileType:
    # Told by the file's first bytes, never by its address or its label, which can name the wrong format.
    if content.startswith(b"%PDF"):
        return "pdf"
    if content.startswith(b"\xd0\xcf\x11\xe0"):
        return "doc"
    if not content.startswith(b"PK\x03\x04"):
        return "html"
    try:
        names = set(zipfile.ZipFile(io.BytesIO(content)).namelist())
    except zipfile.BadZipFile:
        return "zip"
    if "word/document.xml" in names:
        return "docx"
    if "xl/workbook.xml" in names:
        return "xlsx"
    return "zip"


def _download_type(kind: Paged, page: bytes) -> FileType:
    match kind:
        case "calls" | "events":
            return "html"
        case "reports" | "strategies":
            return file_type(page)


# The key a card is named and found by.
CardKey = NewType("CardKey", str)


def card_key(identifier: str) -> CardKey:
    return CardKey(identifier)


def item_key(item: Saved) -> CardKey:
    return card_key(item.identifier)


def edition_key(address: str, start: dt.date) -> CardKey:
    # A page that shows one event at a time keeps one address for every edition: each edition's card is keyed by its
    # address and its start.
    return card_key(f"{address}#{start.isoformat()}")


def _raw(data: Path) -> Path:
    return data / "raw"


def _log(data: Path) -> Path:
    return _raw(data) / "log.csv"


def _cards(data: Path, kind: Kind) -> Path:
    # A kind's cards are in the folder its word names.
    return data / kind


def _rows(data: Path) -> list[dict[str, str]]:
    log = _log(data)
    if not log.exists():
        return []
    with log.open(encoding="utf-8", newline="") as file:
        return list(csv.DictReader(file))


def saved(data: Path, kind: Kind) -> list[Saved]:
    word = layout(kind).saved
    return [
        Saved(
            row["source"],
            row["identifier"],
            row["title"],
            row["link"],
            dt.datetime.fromisoformat(row["fetched"]).date(),
        )
        for row in _rows(data)
        if row["status"] == word
    ]


def already(data: Path, kind: Kind) -> set[tuple[str, str]]:
    # What a kind's run never stores again: every item saved as one of the kinds its run saves.
    return {(item.source, item.identifier) for saves in layout(kind).saves for item in saved(data, saves)}


def unread(data: Path, kind: Kind) -> list[Saved]:
    # Saved, with no file of its own and no row that says it was read with none written, both under its card key,
    # in a fixed order.
    finished = {card_key(row["identifier"]) for row in _rows(data) if row["status"] in get_args(Finished.__value__)}
    has = carded(data, kind)
    return sorted(
        (item for item in saved(data, kind) if item_key(item) not in finished and not has(item_key(item))),
        key=lambda item: (item.source, item.identifier),
    )


def reason_of(error: Exception) -> str:
    return "".join(traceback.format_exception_only(error)).rstrip("\n")


def _add_row(data: Path, row: Row) -> None:
    _raw(data).mkdir(parents=True, exist_ok=True)
    with _log(data).open("a", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        if file.tell() == 0:
            writer.writerow(COLUMNS)
        writer.writerow(row)


def _add_item_row(
    data: Path,
    source: str,
    item: Fetched | Saved,
    fetched: dt.datetime,
    status: Status | Reading | RequestWord | HeldStatus,
    reason: str,
) -> None:
    name = code(item.identifier)
    # An item its file could not title is named by its address.
    title = item.link if item.title is None else item.title
    _add_row(data, (name, source, item.identifier, title, item.link, fetched.isoformat(), status, reason))


def _json(record: JSON) -> bytes:
    return (json.dumps(record, indent=1, ensure_ascii=False) + "\n").encode("utf-8")


def _folder(data: Path, source: str) -> Path:
    folder = _raw(data) / source
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def store(data: Path, kind: Paged, source: str, item: Fetched, page: bytes, fetched: dt.datetime) -> None:
    folder = _folder(data, source)
    name = code(item.identifier)
    (folder / f"{name}.{_download_type(kind, page)}").write_bytes(page)
    match item.record:
        case NoRecord():
            pass
        # A report route's record is named by its form, so the reading knows which rule reads it.
        case Posted(form=form, body=body):
            (folder / f"{name}.{form}.json").write_bytes(_json(body))
        case record:
            (folder / f"{name}.json").write_bytes(_json(record))
    _add_item_row(data, source, item, fetched, layout(kind).saved, "")


def store_project(data: Path, source: str, item: Fetched, activity: str, fetched: dt.datetime) -> None:
    # A project has no page: its stored copy is its record, as IATI's file holds it.
    (_folder(data, source) / f"{code(item.identifier)}.xml").write_bytes(activity.encode("utf-8"))
    _add_item_row(data, source, item, fetched, layout("projects").saved, "")


def store_linked(data: Path, source: str, item: Fetched, page: bytes, document: Document, fetched: dt.datetime) -> None:
    # A report a project links, saved as a report, with IATI's record of the document beside it.
    folder = _folder(data, source)
    name = code(item.identifier)
    (folder / f"{name}.{file_type(page)}").write_bytes(page)
    (folder / f"{name}.{LINKED}").write_bytes(_json(document.model_dump(mode="json")))
    _add_item_row(data, source, item, fetched, layout("reports").saved, "")


def store_failure(data: Path, source: str, item: Fetched, fetched: dt.datetime, reason: str) -> None:
    _add_item_row(data, source, item, fetched, "failed", reason)


def store_run(data: Path, source: str, link: str, fetched: dt.datetime, outcome: Outcome, reason: str) -> None:
    _add_row(data, ("", source, "", "", link, fetched.isoformat(), outcome, reason))


@overload
def stored(data: Path, kind: Literal["calls"], item: Saved) -> JSON | bytes: ...
@overload
def stored(data: Path, kind: Literal["reports", "strategies"], item: Saved) -> Posted | Downloaded: ...
@overload
def stored(data: Path, kind: Literal["projects"], item: Saved) -> str: ...
@overload
def stored(data: Path, kind: Literal["events"], item: Saved) -> bytes: ...
def stored(data: Path, kind: Kind, item: Saved) -> JSON | Posted | Downloaded | bytes | str:
    folder = _raw(data) / item.source
    name = code(item.identifier)
    match kind:
        case "calls":
            record = folder / f"{name}.json"
            return json.loads(record.read_bytes()) if record.exists() else (folder / f"{name}.html").read_bytes()
        # A strategy comes by the reports' routes, so its stored copy has a report's forms.
        case "reports" | "strategies":
            for form in FORMS:
                if (record := folder / f"{name}.{form}.json").exists():
                    return Posted(form, json.loads(record.read_bytes()))
            found: list[FileType] = [kept for kept in FILE_TYPES if (folder / f"{name}.{kept}").exists()]
            [kept] = found
            record = folder / f"{name}.{LINKED}"
            linked = Document.model_validate_json(record.read_bytes()) if record.exists() else None
            return Downloaded(kept, (folder / f"{name}.{kept}").read_bytes(), linked)
        case "projects":
            return (folder / f"{name}.xml").read_text(encoding="utf-8")
        case "events":
            return (folder / f"{name}.html").read_bytes()


def _card_code(key: CardKey) -> str:
    return code(key)[:SHORT_CODE]


def card_name(day: dt.date, title: str, key: CardKey) -> str:
    title = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    # A long title is cut at a hyphen, so a word is never cut in half.
    if len(title) > SHORT_TITLE:
        title = title[: SHORT_TITLE + 1].rsplit("-", 1)[0]
    return f"{day}-{title}-{_card_code(key)}.md"


def carded(data: Path, kind: Kind) -> Callable[[CardKey], bool]:
    # The kind's folder and its sub-folders, listed once: the card key alone finds a card in it.
    codes = {path.stem.rsplit("-", 1)[1] for path in _cards(data, kind).rglob("*.md")}
    return lambda key: _card_code(key) in codes


def store_card(data: Path, kind: Kind, item: Saved, key: CardKey, card: str) -> None:
    folder = _cards(data, kind) / item.source if layout(kind).by_source else _cards(data, kind)
    folder.mkdir(parents=True, exist_ok=True)
    (folder / card_name(item.day, item.title, key)).write_bytes(card.encode("utf-8"))


def card_day(path: str) -> dt.date:
    # The day card_name wrote at the start of a card's file name.
    return dt.date.fromisoformat(PurePosixPath(path).name[:10])


def cards(data: Path, kind: Kind) -> list[tuple[str, str]]:
    return [
        (path.relative_to(data).as_posix(), path.read_bytes().decode("utf-8"))
        for path in sorted(_cards(data, kind).rglob("*.md"))
    ]


def store_feed(data: Path, feed: str) -> None:
    (data / "feed.xml").write_bytes(feed.encode("utf-8"))


def store_left_out(data: Path, link: str, fetched: dt.datetime, reason: str) -> None:
    # A card left out has no code, source, identifier or title to copy; only its web address is written.
    _add_row(data, ("", "", "", "", link, fetched.isoformat(), "left out of the feed", reason))


def store_reading(data: Path, item: Saved, fetched: dt.datetime, status: Reading, reason: str) -> None:
    _add_item_row(data, item.source, item, fetched, status, reason)


def store_answer(data: Path, item: Saved, fetched: dt.datetime, word: RequestWord, answer: str) -> None:
    _add_item_row(data, item.source, item, fetched, word, answer)


def _for(word: RequestWord | HeldWord, kind: Kind) -> HeldStatus:
    return HeldStatus(f"{word} for {kind}")


def store_held_answer(
    data: Path, kind: Kind, document: Saved, fetched: dt.datetime, word: RequestWord, answer: str
) -> None:
    _add_item_row(data, document.source, document, fetched, _for(word, kind), answer)


def store_held(data: Path, kind: Kind, document: Saved, fetched: dt.datetime, word: HeldWord, reason: str) -> None:
    _add_item_row(data, document.source, document, fetched, _for(word, kind), reason)


def held_read(data: Path, kind: Kind) -> set[tuple[str, str]]:
    read = _for("read", kind)
    return {(row["source"], row["identifier"]) for row in _rows(data) if row["status"] == read}


def earlier(data: Path, kind: Kind) -> dict[tuple[str, str], tuple[str, ...]]:
    # For each held document, by its source and identifier, the answers a stopped reading left: those after its last
    # failed row for this kind.
    first, second, failed = _for("first answer", kind), _for("second answer", kind), _for("failed", kind)
    answers: dict[tuple[str, str], list[str]] = {}
    for row in _rows(data):
        document = (row["source"], row["identifier"])
        if row["status"] == failed:
            answers[document] = []
        elif row["status"] == first:
            answers[document] = [row["reason"]]
        elif row["status"] == second:
            answers.setdefault(document, []).append(row["reason"])
    return {document: tuple(each) for document, each in answers.items()}


def found_item(document: Saved, kind: Kind, order: int, title: str, day: dt.date) -> Saved:
    # An item found in a held document has no saved row; its identifier carries its document's.
    return Saved(document.source, f"{document.identifier}#{kind}-{order}", title, document.link, day)


def ended(data: Path) -> set[str]:
    # The identifiers whose rows say their reading ended: a card or a record written, or read with none written.
    words = {*get_args(Written.__value__), *get_args(Finished.__value__)}
    return {row["identifier"] for row in _rows(data) if row["status"] in words}
