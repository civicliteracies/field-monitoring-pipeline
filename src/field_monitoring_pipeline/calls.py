"""Run the steps in order for one kind, for every source of that kind on the watch list.

The command's first word names the kind: calls, reports, strategies, projects or events. Reads the watch list
into its typed entries and keeps the sources of that kind. Fetches each source's items by its route, skips
those already saved, and downloads and stores the rest; an item its source gives no title is titled from its
file when it is saved. An item whose page fails is written in the log and the run carries on. A search that
fails is written in the log and printed as that source's failed run, and the next source is searched. When a
source's items are done, writes one row for it in the log: failed if any item failed, successful if none
failed and at least one was new, nothing new otherwise. The row holds how many items were fetched, how many
were new and how many failed. Then reads the topic list, which stops the run if it cannot be read or breaks
one of its rules, and reads the kind's own saved items by the loops in `loops.py`. A calls run then builds the
feed from every call card and report card it can read back, and the dashboard page from the same cards and the
log, in the folder `site` beside the data folder; a card it cannot read back is left out of both and written in
the log with the reason, and a report whose format cannot be told from the copy its text was read from is shown
with its format not stated and written in the log with the reason, on every calls run that meets it. A
reports run then reads each call already held, once, for the reports it names, and a strategies run each call and
each report already held, once, for the strategies it names. An events run fetches a page that shows one event
at a time on every run, and saves it again only when its words change; it then reads each call, report and strategy already held, once, for the events it names. A projects run reads
the topic list first, since its phrases choose the projects taken, then IATI's list of open files; a list that
cannot be had is each funder's failed run, and the run goes on to the projects already saved and the documents
already held. For each funder it stores the projects it takes that are not yet saved and writes the funder's
row: failed if a file failed, successful if none failed and at least one project was new, nothing new
otherwise, with how many projects were taken, how many were new and how many files failed, then each file that
failed and each file IATI holds no copy of. Each saved project not yet read is checked against the topic list
from its record, with no request: one with no topic gets a set aside row, one that gives no end and did not
start within the 24 months gets a no date stated row with the reason, and each other gets its record, copied
by our code, and a row with its notes. Then each result and evaluation linked by a project taken this run that
has its record, not yet saved, is downloaded and saved as a report, with IATI's record of it beside its file;
a download that fails, the file too large to keep among them, is written in the log with the project that
links it, and tried again on the next run. A project taken this run whose copy cannot be read for its linked
reports gets a failed row. Last it reads each call, report and strategy already held, once, for the projects
it names, as the reports and strategies runs do. Prints the numbers for each source, for the reading and for
the feed and the page, the linked reports or the held documents, and then each failure. Once its work is done, the run ends
with a failure if a page, a search, a file, a download, a reading or a card failed.
"""

import datetime as dt
import functools
import os
import sys
import tomllib
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Literal, get_args, overload

import httpx2

from field_monitoring_pipeline.data import events, extract, iati, projects, reports, strategies
from field_monitoring_pipeline.data.copies import read_from
from field_monitoring_pipeline.data.fetch import (
    DOWNLOAD_FAILURES,
    NO_RECORD,
    Fetched,
    fetch,
    fetch_page,
    kept_size,
    new_client,
)
from field_monitoring_pipeline.data.layout import Finished, Written, counted, layout
from field_monitoring_pipeline.data.models import Activity, Call, Kind, Paged, Report
from field_monitoring_pipeline.data.record import read_card, record_text
from field_monitoring_pipeline.data.settings import EventPage, IatiFunder, Route, TopicList, WatchList
from field_monitoring_pipeline.data.store import (
    CardKey,
    Copy,
    Outcome,
    Saved,
    already,
    card_key,
    carded,
    cards,
    item_key,
    reason_of,
    rows,
    store,
    store_card,
    store_failure,
    store_feed,
    store_left_out,
    store_linked,
    store_no_format,
    store_page,
    store_project,
    store_reading,
    store_run,
    stored,
    unread,
)
from field_monitoring_pipeline.data.tags import Kept, SetAside, check, read_sectors, read_topic_list
from field_monitoring_pipeline.loops import (
    check_first,
    event_end,
    print_read,
    read_held_documents,
    read_own,
    unread_now,
    writes,
)
from field_monitoring_pipeline.presentation.dashboard import page
from field_monitoring_pipeline.presentation.publish import address, feed
from field_monitoring_pipeline.presentation.write import card, event_card, report_card

# The command's first word, checked against the kinds themselves.
KINDS: tuple[Kind, ...] = get_args(Kind.__value__)
# IATI's sector list, kept beside the topic list.
SECTORS = "iati-sectors.json"
# The folder the dashboard page is written in, beside the data folder.
SITE = "site"


def _outcome(failures: int, new: int) -> Outcome:
    # How a run ended for a source: failed if anything failed, successful if something was new, nothing new otherwise.
    return "failed" if failures else "successful" if new else "nothing new"


def _left_out(data: Path, path: str, fetched: dt.datetime, error: ValueError) -> str:
    # A card that cannot be read back is left out of the feed and the page, and written in the log with the reason.
    reason = reason_of(error)
    store_left_out(data, address(path), fetched, reason)
    return f"{path}: {reason}"


@overload
def _readable(
    data: Path, kind: Literal["calls"], fetched: dt.datetime, failures: list[str]
) -> list[tuple[str, Call]]: ...
@overload
def _readable(
    data: Path, kind: Literal["reports"], fetched: dt.datetime, failures: list[str]
) -> list[tuple[str, Report]]: ...
def _readable(
    data: Path, kind: Literal["calls", "reports"], fetched: dt.datetime, failures: list[str]
) -> Sequence[tuple[str, Call | Report]]:
    # Each card of the kind read back into its record by the kind's own reader, by its path; a card that cannot be
    # read is left out.
    readable: list[tuple[str, Call | Report]] = []
    for path, text in cards(data, kind):
        try:
            readable.append((path, read_card(kind, text)))
        except ValueError as error:
            failures.append(_left_out(data, path, fetched, error))
    return readable


def _kept(
    data: Path, reported: list[tuple[str, Report]], fetched: dt.datetime
) -> tuple[dict[str, Copy | None], list[str]]:
    # How the copy each report was read from is kept, for every report. A report whose format cannot be told from it
    # has none: it is shown with its format not stated, and written in the log with the reason, on every run.
    copy = read_from(data)
    kept: dict[str, Copy | None] = {}
    unstated: list[str] = []
    for _, report in reported:
        try:
            kept[report.identifier] = copy(report)
        except ValueError as error:
            kept[report.identifier] = None
            reason = f"not stated: a format; {error}"
            store_no_format(data, report, fetched, reason)
            unstated.append(f"{report.identifier}: {reason}")
    return kept, unstated


def _publish(data: Path, fetched: dt.datetime, listed: TopicList) -> int:
    failures: list[str] = []
    calls = _readable(data, "calls", fetched, failures)
    reported = _readable(data, "reports", fetched, failures)
    store_feed(data, feed(calls, reported))
    print(f"Feed: {len(calls) + len(reported)} cards, {len(failures)} left out")
    kept, unstated = _kept(data, reported, fetched)
    # The log's rows are read after this run's rows are written, so the page shows them. The site folder sits beside
    # the data folder, never under it, even when the data folder is the current one.
    logged = rows(data)
    site = data.resolve().parent / SITE
    store_page(site, page(calls, reported, logged, kept, listed))
    called, reports_shown = counted(len(calls), "call", "calls"), counted(len(reported), "report", "reports")
    print(f"Page: {called}, {reports_shown}, {counted(len(logged), 'log row', 'log rows')}")
    for line in [*failures, *unstated]:
        print(line)
    return len(failures)


def _linked(
    data: Path,
    source_id: str,
    project: str,
    record: Activity,
    done: set[tuple[str, str]],
    client: httpx2.Client,
    fetched: dt.datetime,
) -> list[str]:
    # Each result or evaluation a project taken links, not yet saved, saved as a report with IATI's record of it.
    failures: list[str] = []
    for document in iati.reports(record):
        if (source_id, document.url) in done:
            continue
        item = Fetched(document.url, document.url, document.title, NO_RECORD)
        try:
            page = kept_size(client.get(iati.download(document.url), follow_redirects=True).raise_for_status().content)
        except DOWNLOAD_FAILURES as error:
            error.add_note(f"linked by {project}")
            reason = reason_of(error)
            store_failure(data, source_id, item, fetched, reason)
            failures.append(f"{document.url}: {reason}")
            continue
        store_linked(data, source_id, reports.titled(item, page), page, document, fetched)
        done.add((source_id, document.url))
    return failures


def _projects(
    data: Path, watch: WatchList, topic_list: Path, client: httpx2.Client, fetched: dt.datetime, key: str
) -> int:
    # The topic list is read first, since the phrases choose the projects taken from IATI's files.
    funders = watch.funders()
    listed = read_topic_list(topic_list, ())
    names = read_sectors(topic_list.parent / SECTORS)
    failed, chosen = _funders(data, funders, [phrase.text for phrase in listed.phrases()], client, fetched)
    failed += _copied(data, listed, names, fetched)
    failed += _linked_reports(data, chosen, client, fetched)
    end = writes(data, "projects", fetched, record_text)
    held = read_held_documents(data, "projects", listed, client, fetched, key, projects.prepare_held, end, funders)
    return failed + held


def _project_item(each: iati.Chosen) -> Fetched:
    return Fetched(each.identifier, iati.link(each.identifier), each.title, NO_RECORD)


def _funders(
    data: Path, funders: Mapping[str, IatiFunder], phrases: list[str], client: httpx2.Client, fetched: dt.datetime
) -> tuple[int, list[tuple[str, iati.Chosen]]]:
    # Each funder's projects taken, stored when not yet saved, then the funder's row.
    try:
        files = iati.listed(client)
    except (*DOWNLOAD_FAILURES, ValueError) as error:
        reason = reason_of(error)
        for source_id in funders:
            store_run(data, source_id, iati.FILES, fetched, "failed", reason)
        print(f"IATI's list of files: {reason}")
        return len(funders), []
    done = already(data, "projects")
    failed = 0
    chosen: list[tuple[str, iati.Chosen]] = []
    for source_id, funder in funders.items():
        answer = iati.projects(funder, files, phrases, client, fetched.date())
        new = 0
        for each in answer.projects:
            chosen.append((source_id, each))
            if (source_id, each.identifier) not in done:
                store_project(data, source_id, _project_item(each), each.record, fetched)
                new += 1
        failures = [f"{file}: {reason_of(error)}" for file, error in answer.failed]
        lines = [*failures, *(f"{name}: IATI holds no copy, so it is not read" for name in answer.no_copy)]
        counts = f"{len(answer.projects)} projects, {new} new, {len(failures)} files failed"
        store_run(data, source_id, iati.FILES, fetched, _outcome(len(failures), new), "; ".join([counts, *lines]))
        print(f"{funder.name}: {counts}")
        for line in lines:
            print(line)
        failed += len(failures)
    return failed, chosen


def _linked_reports(
    data: Path, chosen: list[tuple[str, iati.Chosen]], client: httpx2.Client, fetched: dt.datetime
) -> int:
    # The reports the week's projects taken link come after the run rows and the records, so a failed download
    # changes no funder's row.
    done = already(data, "projects")
    has = carded(data, "projects")
    linked: list[str] = []
    unreadable = 0
    for source_id, each in chosen:
        if not has(card_key(each.identifier)):
            continue
        # The copy taken this week is read again: in the week a project is saved it was read just before, so only a
        # copy changed since an earlier week's record can fail here.
        try:
            record = iati.activity(each.record)
        except ValueError as error:
            error.add_note("read for its linked reports")
            reason = reason_of(error)
            store_failure(data, source_id, _project_item(each), fetched, reason)
            print(f"{each.identifier}: {reason}")
            unreadable += 1
            continue
        linked += _linked(data, source_id, each.identifier, record, done, client, fetched)
    print(f"Linked reports: {len(linked)} failed")
    for failure in linked:
        print(failure)
    return unreadable + len(linked)


def _copied(data: Path, listed: TopicList, names: Mapping[str, str], fetched: dt.datetime) -> int:
    # Each saved project not yet read: its record copied by our code, checked, then its record written or set aside.
    read_now: set[CardKey] = set()
    tried = 0
    words = layout("projects")
    aside = 0
    ends: Counter[Written | Finished] = Counter()
    failures: list[str] = []
    for item in unread_now(unread(data, "projects"), read_now):
        tried += 1
        try:
            record = iati.activity(stored(data, "projects", item))
        except ValueError as error:
            reason = reason_of(error)
            store_reading(data, item, fetched, "failed", reason)
            failures.append(f"{item.identifier}: {reason}")
            continue
        match check(listed, projects.subject(record, listed, names), ()):
            case SetAside(reason=reason):
                store_reading(data, item, fetched, "set aside", reason)
                aside += 1
                continue
            case Kept() if (reason := iati.undated(record, fetched.date())) is not None:
                store_reading(data, item, fetched, "no date stated", reason)
                ends["no date stated"] += 1
            case Kept(topics=topics):
                made = projects.project(record, item, listed, topics)
                store_card(data, "projects", item, item_key(item), record_text(made))
                store_reading(data, item, fetched, words.written, "; ".join(projects.notes(made, listed, names)))
                ends[words.written] += 1
        read_now.add(item_key(item))
    return print_read("projects", tried, ends, aside, failures)


def run(
    kind: Kind, data: Path, watch_list: Path, topic_list: Path, client: httpx2.Client, fetched: dt.datetime, key: str
) -> int:
    with watch_list.open("rb") as file:
        watch = WatchList.model_validate(tomllib.load(file))
    match kind:
        case "projects":
            return _projects(data, watch, topic_list, client, fetched, key)
        case "calls" | "reports" | "strategies" | "events":
            return _collected(kind, data, watch.routes(kind), topic_list, client, fetched, key)


def _collected(
    kind: Paged,
    data: Path,
    sources: Mapping[str, Route],
    topic_list: Path,
    client: httpx2.Client,
    fetched: dt.datetime,
    key: str,
) -> int:
    done = already(data, kind)
    failed = 0
    for source_id, source in sources.items():
        name, url = source.name, source.url
        try:
            items = fetch(source, client, fetched.date())
        except (*DOWNLOAD_FAILURES, ValueError) as error:
            # A request that failed names the address it asked; a reply that could not be read names the source's.
            link = str(error.request.url) if isinstance(error, httpx2.HTTPError) else url
            reason = reason_of(error)
            store_run(data, source_id, link, fetched, "failed", reason)
            print(f"{name}: {reason}")
            failed += 1
            continue
        new = 0
        failures: list[str] = []
        for item in items:
            if (source_id, item.identifier) in done:
                continue
            try:
                page = fetch_page(source, item, client)
            except DOWNLOAD_FAILURES as error:
                reason = reason_of(error)
                store_failure(data, source_id, item, fetched, reason)
                failures.append(f"{item.identifier}: {reason}")
                continue
            store(data, kind, source_id, reports.titled(item, page), page, fetched)
            new += 1
        counts = f"{counted(len(items), layout(kind).one, kind)}, {new} new, {len(failures)} failed"
        store_run(data, source_id, url, fetched, _outcome(len(failures), new), counts)
        print(f"{name}: {counts}")
        for failure in failures:
            print(failure)
        failed += len(failures)
    listed = read_topic_list(topic_list, tuple(topic for source in sources.values() for topic in source.topics))

    def own(item: Saved) -> tuple[str, ...]:
        # A saved item whose source has left the watch list is still checked, with no topics of its source.
        return sources[item.source].topics if item.source in sources else ()

    # Each arm hands its kind's reader and the function that makes its file's text to the shared loops, which
    # are generic over what a reading gives. For a kind with a card the type check holds the reader and the card
    # writer together; a strategy's file is its record alone, written by a function that takes any record, so
    # the run's test holds it, by reading the run's files back as strategies.
    match kind:
        case "calls":
            checked = check_first(listed, own, extract.subject, extract.prepare)
            load = functools.partial(stored, data, "calls")
            failed += read_own(data, kind, client, fetched, key, load, checked, writes(data, kind, fetched, card))
            failed += _publish(data, fetched, listed)
        case "reports":
            checked = check_first(listed, own, reports.subject, reports.prepare)
            load = functools.partial(stored, data, "reports")
            end = writes(data, kind, fetched, report_card)
            failed += read_own(data, kind, client, fetched, key, load, checked, end)
            failed += read_held_documents(data, kind, listed, client, fetched, key, reports.prepare_held, end, sources)
        case "strategies":
            checked = check_first(listed, own, reports.subject, strategies.prepare)
            load = functools.partial(stored, data, "strategies")
            end = writes(data, kind, fetched, record_text)
            failed += read_own(data, kind, client, fetched, key, load, checked, end)
            failed += read_held_documents(
                data, kind, listed, client, fetched, key, strategies.prepare_held, end, sources
            )
        case "events":
            # A page that shows one event at a time is known by its source's route; its edition gets the card.
            today = fetched.date()
            checked = check_first(listed, own, events.subject, functools.partial(events.prepare, today))
            load = functools.partial(stored, data, "events")
            ending = event_end(data, fetched, event_card, lambda item: isinstance(sources.get(item.source), EventPage))
            failed += read_own(data, kind, client, fetched, key, load, checked, ending)
            held_events = functools.partial(events.prepare_held, today)
            failed += read_held_documents(data, kind, listed, client, fetched, key, held_events, ending, sources)
    return failed


def _kind(word: str) -> Kind:
    for kind in KINDS:
        if kind == word:
            return kind
    raise SystemExit(f"the first word must be one of: {', '.join(KINDS)}")


def main() -> None:
    fetched = dt.datetime.now(dt.UTC).replace(microsecond=0)
    kind = _kind(sys.argv[1])
    with new_client() as client:
        failed = run(
            kind,
            Path(sys.argv[2]),
            Path("config/sources.toml"),
            Path("config/tags.toml"),
            client,
            fetched,
            os.environ["GEMINI_API_KEY"],
        )
    if failed:
        sys.exit(1)


if __name__ == "__main__":
    main()
