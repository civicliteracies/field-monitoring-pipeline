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
run ended for it, a row for each card that could not be read back, which was left out of the feed and of
the dashboard page (the row's word names only the feed), and, on every run that builds the page and finds a
report whose format cannot be told from the copy its text was read from, a row for it, written from its card.
A call's copy is read as the source's record of it when one is kept, else as its page, and a report's as its
post when it has one. Every row's reason for an error is written by one function, the error's type first and
each note on its own line. What a step produced is written before the row that says the step is done. The feed,
built from the cards, sits beside them and is written again on every run that reaches its end; the dashboard
page, built from the cards and the log, is written in a folder beside the data folder, never under it, and is
not kept. An item counts as stored once it has its kind's saved row, and as read once it has its card or
record, or a set aside row for its own source's copy; an event also once any copy of it has an ended, no date
stated, edition carded or edition already carded row, and a funded project once any copy of it has a no date
stated row. Each kind's words, and how the run counts them, are in `layout.py`.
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
from typing import Literal, NewType, TypedDict, TypeIs, cast, get_args, overload

from field_monitoring_pipeline.data.fetch import JSON, Fetched, Form, NoRecord, Posted, code
from field_monitoring_pipeline.data.layout import Finished, SavedWord, Written, layout
from field_monitoring_pipeline.data.models import Document, Held, Kind, Paged, Report

FORMS: tuple[Form, ...] = get_args(Form.__value__)


class LogRow[S: str = str](TypedDict):
    # A row of the log, each column by its name, in the log's order: written with a status the code names, read back
    # with any.
    code: str
    source: str
    identifier: str
    title: str
    link: str
    fetched: str
    status: S
    reason: str


COLUMNS = tuple(LogRow.__annotations__)
SHORT_TITLE = 60
SHORT_CODE = 10
# The log, by its path under the data folder.
LOG = PurePosixPath("raw", "log.csv")
# The dashboard page's name in its site folder.
PAGE = "index.html"
type Status = SavedWord | Literal["failed"]
type Reading = Written | Literal["failed"] | Finished
type AnswerWord = Literal["first answer", "second answer"]
# The rows a request writes beside its answers: one turned away for too many requests, and a reply with no text.
type TurnedAway = Literal["turned away"]
type NoText = Literal["no text"]
type RequestWord = AnswerWord | TurnedAway | NoText
type Outcome = Literal["successful", "failed", "nothing new"]
type LeftOut = Literal["left out of the feed"]
# A report whose format cannot be told from the copy its text was read from.
type NoFormat = Literal["no format stated"]
type HeldWord = Literal["read", "failed"]
# The words a held document's status is written with: a request's, or the reading's own.
type HeldStatusWord = RequestWord | HeldWord
# A held document's status: its word and the kind it was read for, written as "<word> for <kind>" by held_status alone.
HeldStatus = NewType("HeldStatus", str)
# Every status a row is written with.
type LogStatus = Status | Reading | RequestWord | Outcome | LeftOut | NoFormat | HeldStatus


@dataclass(frozen=True)
class Saved:
    source: str
    identifier: str
    title: str
    link: str
    day: dt.date


# The suffix of IATI's record of a document a project links, saved beside the document.
LINKED = "iati.json"


# The kind of file a download is, which its stored name ends with. An old Word or Excel file shares one
# opening, and every old file met on the real sources was a Word file; a packed file holding neither a Word
# document nor a workbook stays a packed file.
type FileType = Literal["html", "pdf", "docx", "xlsx", "doc", "zip"]
FILE_TYPES: tuple[FileType, ...] = get_args(FileType.__value__)
# The source's record of a call, which its reading reads in place of its page.
type CallRecord = Literal["record"]
# How a saved document's copy is kept, as its reading reads it: a call's record or a report's post when one is kept,
# else its page or file as downloaded. IATI's record beside a report a project links is not its copy.
type Copy = Form | FileType | CallRecord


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


def edition(page: Saved, start: dt.date) -> Saved:
    # The edition a one-event page shows, as an item of its own under its key.
    return Saved(page.source, edition_key(page.link, start), page.title, page.link, page.day)


def _raw(data: Path) -> Path:
    return data / "raw"


def _log(data: Path) -> Path:
    return data / LOG


def _cards(data: Path, kind: Kind) -> Path:
    # A kind's cards are in the folder its word names.
    return data / kind


def rows(data: Path) -> list[LogRow]:
    log = _log(data)
    if not log.exists():
        return []
    with log.open(encoding="utf-8", newline="") as file:
        header, *lines = list(csv.reader(file)) or [[]]
    # Each row is read by the log's columns: a log with other columns, or a row with another number of cells, is refused.
    if header != list(COLUMNS) or any(len(line) != len(COLUMNS) for line in lines):
        message = f"The log does not hold the columns {', '.join(COLUMNS)} on every row."
        raise ValueError(message)
    return [cast("LogRow", dict(zip(COLUMNS, line, strict=True))) for line in lines]


def saved_in(logged: list[LogRow], kind: Kind) -> list[Saved]:
    word = layout(kind).saved
    return [
        Saved(
            row["source"],
            row["identifier"],
            row["title"],
            row["link"],
            dt.datetime.fromisoformat(row["fetched"]).date(),
        )
        for row in logged
        if row["status"] == word
    ]


def saved(data: Path, kind: Kind) -> list[Saved]:
    return saved_in(rows(data), kind)


def already(data: Path, kind: Kind) -> set[tuple[str, str]]:
    # What a kind's run never stores again: every item saved as one of the kinds its run saves.
    return {(item.source, item.identifier) for saves in layout(kind).saves for item in saved(data, saves)}


def unread(data: Path, kind: Kind) -> list[Saved]:
    # Saved, with no file under its card key and no row that ends it, in a fixed order. A set aside row ends only its
    # own source's copy; any other ending row ends every copy of the address, once its source saved it as the kind.
    logged, has, done = rows(data), carded(data, kind), get_args(Finished.__value__)
    ends = {(row["source"], row["identifier"], row["status"] == "set aside") for row in logged if row["status"] in done}
    mine = saved_in(logged, kind)
    finished = {item_key(item) for item in mine if (item.source, item.identifier, False) in ends}
    left = (item for item in mine if (item.source, item.identifier, True) not in ends and not has(item_key(item)))
    return sorted(
        (item for item in left if item_key(item) not in finished), key=lambda item: (item.source, item.identifier)
    )


def reason_of(error: Exception) -> str:
    return "".join(traceback.format_exception_only(error)).rstrip("\n")


def _add_row(data: Path, row: LogRow[LogStatus]) -> None:
    _raw(data).mkdir(parents=True, exist_ok=True)
    with _log(data).open("a", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, COLUMNS, lineterminator="\n")
        if file.tell() == 0:
            writer.writeheader()
        writer.writerow(row)


def _logged(link: str, fetched: dt.datetime, status: LogStatus, reason: str, source: str = "") -> LogRow[LogStatus]:
    # A row with no item named, as a source's run has; a card left out has no source either.
    return LogRow(
        code="",
        source=source,
        identifier="",
        title="",
        link=link,
        fetched=fetched.isoformat(),
        status=status,
        reason=reason,
    )


def _add_item_row(
    data: Path,
    source: str,
    item: Fetched | Saved | Report,
    fetched: dt.datetime,
    status: Status | Reading | RequestWord | NoFormat | HeldStatus,
    reason: str,
) -> None:
    # An item its file could not title is named by its address.
    title = item.link if item.title is None else item.title
    row = _logged(item.link, fetched, status, reason, source)
    row.update({"code": code(item.identifier), "identifier": item.identifier, "title": title})
    _add_row(data, row)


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
    _add_row(data, _logged(link, fetched, outcome, reason, source))


@overload
def stored_as(data: Path, kind: Literal["calls"], item: Saved) -> CallRecord | FileType: ...
@overload
def stored_as(data: Path, kind: Literal["reports", "strategies"], item: Saved) -> Form | FileType: ...
@overload
def stored_as(data: Path, kind: Held, item: Saved) -> Copy: ...
def stored_as(data: Path, kind: Held, item: Saved) -> Copy:
    # How a saved document's copy is kept, as its reading reads it: a call's as the source's record of it, or its
    # page; a report's or a strategy's as a post by the form it came in, or a download by the kind of file its first
    # bytes showed. No copy, or two kinds of one, is refused, naming what was found.
    folder, name = _raw(data) / item.source, code(item.identifier)
    records: tuple[tuple[Copy, str], ...] = (
        (("record", "json"),) if kind == "calls" else tuple((form, f"{form}.json") for form in FORMS)
    )
    found: list[Copy] = [copy for copy, suffix in records if (folder / f"{name}.{suffix}").exists()]
    found = found or [copy for copy in FILE_TYPES if (folder / f"{name}.{copy}").exists()]
    if len(found) != 1:
        message = f"{item.identifier} has {len(found)} copies in {item.source}, not one: {', '.join(found) or 'none'}"
        raise ValueError(message)
    return found[0]


def _posted(kept: Form | FileType) -> TypeIs[Form]:
    return kept in FORMS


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
            if stored_as(data, kind, item) == "record":
                return json.loads((folder / f"{name}.json").read_bytes())
            return (folder / f"{name}.html").read_bytes()
        # A strategy comes by the reports' routes, so its stored copy has a report's forms.
        case "reports" | "strategies":
            kept = stored_as(data, kind, item)
            if _posted(kept):
                return Posted(kept, json.loads((folder / f"{name}.{kept}.json").read_bytes()))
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


def cards(data: Path, kind: Kind) -> list[tuple[str, str]]:
    return [
        (path.relative_to(data).as_posix(), path.read_bytes().decode("utf-8"))
        for path in sorted(_cards(data, kind).rglob("*.md"))
    ]


def store_feed(data: Path, feed: str) -> None:
    (data / "feed.xml").write_bytes(feed.encode("utf-8"))


def store_page(site: Path, page: str) -> None:
    # The site folder is given by the run: beside the data folder, so the step that commits the data never takes it.
    site.mkdir(parents=True, exist_ok=True)
    (site / PAGE).write_bytes(page.encode("utf-8"))


def store_left_out(data: Path, link: str, fetched: dt.datetime, reason: str) -> None:
    # A card left out has no code, source, identifier or title to copy; only its web address is written.
    _add_row(data, _logged(link, fetched, "left out of the feed", reason))


def store_reading(data: Path, item: Saved, fetched: dt.datetime, status: Reading, reason: str) -> None:
    _add_item_row(data, item.source, item, fetched, status, reason)


def store_answer(data: Path, item: Saved, fetched: dt.datetime, word: RequestWord, answer: str) -> None:
    _add_item_row(data, item.source, item, fetched, word, answer)


def held_status(word: HeldStatusWord, kind: Kind) -> HeldStatus:
    return HeldStatus(f"{word} for {kind}")


def store_held_answer(
    data: Path, kind: Kind, document: Saved, fetched: dt.datetime, word: RequestWord, answer: str
) -> None:
    _add_item_row(data, document.source, document, fetched, held_status(word, kind), answer)


def store_held(data: Path, kind: Kind, document: Saved, fetched: dt.datetime, word: HeldWord, reason: str) -> None:
    _add_item_row(data, document.source, document, fetched, held_status(word, kind), reason)


def held_read(data: Path, kind: Kind) -> set[str]:
    # The identifiers of the documents read for the kind, whichever source saved the copy that was read.
    read = held_status("read", kind)
    return {row["identifier"] for row in rows(data) if row["status"] == read}


def earlier(data: Path, kind: Kind) -> dict[tuple[str, str], tuple[str, ...]]:
    # For each held document, by its source and identifier, the answers a stopped reading left: those after its last
    # failed row for this kind.
    first, second, failed = (
        held_status("first answer", kind),
        held_status("second answer", kind),
        held_status("failed", kind),
    )
    answers: dict[tuple[str, str], list[str]] = {}
    for row in rows(data):
        document = (row["source"], row["identifier"])
        if row["status"] == failed:
            answers[document] = []
        elif row["status"] == first:
            answers[document] = [row["reason"]]
        elif row["status"] == second:
            answers.setdefault(document, []).append(row["reason"])
    return {document: tuple(each) for document, each in answers.items()}


def found_mark(kind: Kind) -> str:
    # What stands between a held document's identifier and the order of an item of the kind found in it.
    return f"#{kind}-"


def found_item(document: Saved, kind: Kind, order: int, title: str, day: dt.date) -> Saved:
    # An item found in a held document has no saved row; its identifier carries its document's.
    return Saved(document.source, f"{document.identifier}{found_mark(kind)}{order}", title, document.link, day)


def store_no_format(data: Path, report: Report, fetched: dt.datetime, reason: str) -> None:
    # A report whose format cannot be told from its copy is shown with its format not stated; its card names no source.
    _add_item_row(data, "", report, fetched, "no format stated", reason)


def ended(data: Path) -> set[str]:
    # The identifiers whose rows say their reading ended: a card or a record written, or read with none written.
    words = {*get_args(Written.__value__), *get_args(Finished.__value__)}
    return {row["identifier"] for row in rows(data) if row["status"] in words}
