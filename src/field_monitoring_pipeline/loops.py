"""The reading loops the runs share: a kind's own saved items, read by the calls, reports, strategies and events runs,
and the documents already held, read by the reports, strategies, projects and events runs.

Takes each saved item of the kind that has neither its card or record nor a set aside row, in a fixed order. Checks it
against the topic list, from what was stored for it and the topics its source names, before any request: an item with
no topic gets a set aside row with the check's reason and is never read. An item with topics is read with them, and a
row is written for each answer the model gives, as it arrives. Writes the item's card, or a strategy's record, and a
row with the reading's notes, or a failed row with the reason, so the next run checks and reads it again.
For a held document, each answer is written in the log as it arrives, so its reading, if it stopped, goes on from the
answers it left. Each item found is checked against the topic list on what its line gives, then gets its card or
record, or its set aside row; the held document's own row, read or failed for the run's kind, comes last. A document
the kind's own sources gave is not read for that kind: a report a project links is read by reports.
An event's reading ends in its card, or in a row with no card: ended, when its last day is before the run's
day, or no date stated. A page that shows one event at a time gives its edition's card, keyed by the page's
address and the edition's start, with the card's own row; the page's row then says whether this reading carded
the edition or an earlier one had, with the edition's key and this reading's notes.
"""

import datetime as dt
import functools
from collections import Counter
from collections.abc import Callable, Collection, Iterator
from pathlib import Path

import httpx2

from field_monitoring_pipeline.data import extract, reports
from field_monitoring_pipeline.data.events import Ended, Ending, NoDate
from field_monitoring_pipeline.data.layout import Finished, Written, counted, layout
from field_monitoring_pipeline.data.models import Event, Held, Kind, Topic
from field_monitoring_pipeline.data.reading import Found, Prepared, read
from field_monitoring_pipeline.data.settings import TopicList
from field_monitoring_pipeline.data.store import (
    CardKey,
    Saved,
    carded,
    earlier,
    ended,
    found_item,
    held_read,
    item_key,
    reason_of,
    saved,
    store_answer,
    store_card,
    store_held,
    store_held_answer,
    store_reading,
    stored,
    unread,
)
from field_monitoring_pipeline.data.store import (
    edition as edition_of,
)
from field_monitoring_pipeline.data.tags import Kept, SetAside, Subject, check


def check_first[K, R](
    listed: TopicList,
    own: Callable[[Saved], tuple[str, ...]],
    subject: Callable[[Saved, K], Subject],
    prepare: Callable[[Saved, K, tuple[Topic, ...]], Prepared[R]],
) -> Callable[[Saved, K], Prepared[R] | SetAside]:
    # An item's topic check, made before its reading: the reader gives the subject, the check decides,
    # and the reader prepares the reading with the topics the check made.
    def checked(item: Saved, kept: K) -> Prepared[R] | SetAside:
        match check(listed, subject(item, kept), own(item)):
            case SetAside() as aside:
                return aside
            case Kept(topics=found):
                return prepare(item, kept, found)

    return checked


def read_own[K, R](
    data: Path,
    kind: Kind,
    client: httpx2.Client,
    fetched: dt.datetime,
    key: str,
    load: Callable[[Saved], K],
    prepare: Callable[[Saved, K], Prepared[R] | SetAside],
    end: Callable[[Saved, R, list[str]], Written | Finished],
) -> int:
    read_now: set[CardKey] = set()
    tried = 0
    ends: Counter[Written | Finished] = Counter()
    aside = 0
    failures: list[str] = []
    for item in unread_now(unread(data, kind), read_now):
        tried += 1
        # Outside the item's try: a stored copy that cannot be read at all is our own fault and stops the run.
        kept = load(item)
        keep = functools.partial(store_answer, data, item, fetched)
        try:
            match prepare(item, kept):
                case SetAside(reason=reason):
                    store_reading(data, item, fetched, "set aside", reason)
                    aside += 1
                    continue
                case prepared:
                    made, notes = read(prepared, key, client, keep)
        except (ValueError, httpx2.HTTPError) as error:
            reason = reason_of(error)
            store_reading(data, item, fetched, "failed", reason)
            failures.append(f"{item.identifier}: {reason}")
            continue
        ends[end(item, made, notes)] += 1
        read_now.add(item_key(item))
    return print_read(kind, tried, ends, aside, failures)


def unread_now(items: list[Saved], read_now: set[CardKey]) -> Iterator[Saved]:
    return (item for item in items if not skipped(item, read_now))


def skipped(item: Saved, read_now: set[CardKey]) -> bool:
    # An item counts as read once it has its card or a row that ends it, within a run as in a later one: a copy
    # another source saved of an address read earlier in this run is skipped, and tried when that reading
    # failed or set it aside, since each source names its own topics.
    return item_key(item) in read_now


def print_read(kind: Kind, items: int, ends: Counter[Written | Finished], aside: int, failures: list[str]) -> int:
    # A run's account of its own items, then each failure; the failures are what the run counts.
    words = layout(kind)
    others = "".join(f", {ends[each]} {each}" for each in words.ends)
    print(
        f"Read: {counted(items, words.one, kind)}, {counted(ends[words.written], words.written, words.printed)}, "
        f"{aside} set aside{others}, {len(failures)} failed"
    )
    for failure in failures:
        print(failure)
    return len(failures)


def _document(data: Path, kind: Held, document: Saved) -> Callable[[], str]:
    # A held document's text is its own kind's reader's to give. Its stored copy is read now, outside the
    # document's try, as an own item's is; its text is made inside it. A strategy comes by the reports' routes,
    # so the reports' reader gives its text.
    match kind:
        case "calls":
            kept = stored(data, "calls", document)
            return lambda: extract.held_text(kept)
        case "reports" | "strategies":
            copy = stored(data, kind, document)
            return lambda: reports.held_text(document, copy)


def read_held_documents[R](
    data: Path,
    kind: Kind,
    listed: TopicList,
    client: httpx2.Client,
    fetched: dt.datetime,
    key: str,
    prepare: Callable[[str, tuple[str, ...]], Prepared[list[Found[R]]]],
    end: Callable[[Saved, R, list[str]], Written | Finished],
    sources: Collection[str],
) -> int:
    read_before = held_read(data, kind)
    words = layout(kind)
    # A document read for the kind in an earlier run is left out, whatever source saved it.
    documents: list[tuple[Held, Saved]] = [
        (holds, document)
        for holds in words.holds
        for document in sorted(saved(data, holds), key=lambda document: (document.source, document.identifier))
        if document.identifier not in read_before and document.source not in sources
    ]
    read_now: set[CardKey] = set()
    written = 0
    failures: list[str] = []
    # The log and the kind's folder are read once: an item found in one document is never found in another.
    answers, done, has = earlier(data, kind), ended(data), carded(data, kind)
    for holds, document in documents:
        if skipped(document, read_now):
            continue
        text = _document(data, holds, document)
        keep = functools.partial(store_held_answer, data, kind, document, fetched)
        given = answers.get((document.source, document.identifier), ())
        try:
            found, notes = read(prepare(text(), given), key, client, keep)
        except (ValueError, httpx2.HTTPError) as error:
            reason = reason_of(error)
            store_held(data, kind, document, fetched, "failed", reason)
            failures.append(f"{document.identifier}: {reason}")
            continue
        for each in found:
            item = found_item(document, kind, each.order, each.subject.title, fetched.date())
            # After a stop the same answers give the same items: an item already given its row gets nothing more,
            # and one whose file was written before its row gets that row and no second file.
            if item.identifier in done:
                continue
            if has(item_key(item)):
                store_reading(data, item, fetched, words.written, "; ".join(each.notes))
                continue
            # A found item exists only in the reading's answer, so its topic check comes after the reading.
            match check(listed, each.subject, ()):
                case SetAside(reason=reason):
                    store_reading(data, item, fetched, "set aside", reason)
                case Kept(topics=topics):
                    if end(item, each.record(item, topics), each.notes) == words.written:
                        written += 1
        # The document's own row comes after its items' cards and rows, so a run that stops between them reads it again.
        store_held(data, kind, document, fetched, "read", "; ".join([f"{len(found)} found", *notes]))
        read_now.add(item_key(document))
    cards = counted(written, words.written, words.printed)
    print(f"Held documents: {len(read_now)} read, {cards}, {len(failures)} failed")
    for failure in failures:
        print(failure)
    return len(failures)


def writes[R](
    data: Path, kind: Kind, fetched: dt.datetime, card: Callable[[R], str]
) -> Callable[[Saved, R, list[str]], Written | Finished]:
    # The end of a reading that always gives a file: the item's card or record, then its row with the notes.
    words = layout(kind)

    def end(item: Saved, made: R, notes: list[str]) -> Written | Finished:
        store_card(data, kind, item, item_key(item), card(made))
        store_reading(data, item, fetched, words.written, "; ".join(notes))
        return words.written

    return end


def event_end(
    data: Path, fetched: dt.datetime, card: Callable[[Event], str], one_event: Callable[[Saved], bool]
) -> Callable[[Saved, Ending, list[str]], Written | Finished]:
    # An event's reading ends in a card, or in a row with no card: ended, or no date stated. An event from a page
    # that shows one event at a time gets its edition's card, keyed by its address and start, with the card's own
    # row; then the page's row says its edition was carded, by this reading or by an earlier one that stopped, with
    # the edition's key and this reading's notes. The word given back is the one the printed line counts, so a page
    # whose edition this reading carded counts as a card written.
    def end(item: Saved, made: Ending, notes: list[str]) -> Written | Finished:
        reason = "; ".join(notes)
        match made:
            case Ended(last=last):
                store_reading(data, item, fetched, "ended", "; ".join([f"its last day, {last}, has passed", *notes]))
                return "ended"
            case NoDate():
                store_reading(data, item, fetched, "no date stated", reason)
                return "no date stated"
            case Event() if not one_event(item):
                store_card(data, "events", item, item_key(item), card(made))
                store_reading(data, item, fetched, "card written", reason)
                return "card written"
            case Event():
                edition = edition_of(item, made.start.date)
                key = item_key(edition)
                if carded(data, "events")(key):
                    if key not in ended(data):
                        store_reading(data, edition, fetched, "card written", reason)
                    store_reading(data, item, fetched, "edition already carded", "; ".join([key, *notes]))
                    return "edition already carded"
                store_card(data, "events", edition, key, card(made.model_copy(update={"identifier": key})))
                store_reading(data, edition, fetched, "card written", reason)
                store_reading(data, item, fetched, "edition carded", "; ".join([key, *notes]))
                return "card written"

    return end
