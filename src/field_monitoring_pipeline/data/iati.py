"""Read a watched funder's projects in CLI's field from IATI's open files, and the record of each project taken.

IATI's open service lists every published file once, with its publisher's short name and the address of IATI's
own copy. A funder's files are those listed under its short names, read in the order of their names; a file IATI
holds no copy of is not read, and its funder's row names it; a short name of the funder under which IATI lists no
file fails its funder's row. A project is taken when its reporting organisation is one of the funder's references
and it is in implementation, finalisation or closed (status 2, 3 or 4); when its actual end, else its planned end,
is no more than 24 months before the run's day, or it gives no end; and when its title, a
description or a sector's label holds a phrase of the topic list, matched as the topic check matches it, or it
carries one of the funder's sector codes in the five-digit sector code list, the one a sector is in when it names
none. An end that cannot be read as a date does not leave the project out, and its record's reading fails it. A
project taken that gives no end is placed by its actual start, else its planned start: one that started no more
than 24 months before the run's day ended within them, since a project ends after it starts; any other is given
its reason, an end date not stated, with its start or with a start date not stated too. Of
the copies of one identifier in the files read, the one its publisher updated last decides, by its own update time,
and of copies updated at the same time, the first. Each project taken is its record as the file writes it, its
text unchanged. A file that fails to download or to read is kept with its address and its error, and the projects
of the funder's other files are taken.

A stored record is read into the facts its project's record copies, each with the field written out as one plain
line. Where a fact is given in several languages the English one is taken, written as English by its own language
or the project's, else the first given. A text left empty or given as "None" has no value, a description with
none has no entry, and an organisation's reference given as "null" has none. An organisation is written once, with
every role it is given. A commitment's or a budget's currency is its value's own, else the project's. A budget is
copied only for a project with no outgoing commitment. A code this module does not know fails the record, and so
does a value or a percentage that is not a number, naming the part it stands in.
"""

import datetime as dt
import re

# The checker refuses this module by name; IATI's files are read with it because its engine, from version 2.7.2,
# reads no entity from outside the file and stops one that multiplies the text past its limit. The list checks
# the engine's version before any file is read.
import xml.etree.ElementTree as ET  # noqa: S405
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from urllib.parse import quote
from xml.parsers import expat

import httpx2
from pydantic import BaseModel, ConfigDict

from field_monitoring_pipeline.data.fetch import DOWNLOAD_FAILURES, on_or_after
from field_monitoring_pipeline.data.models import (
    Activity,
    Budget,
    BudgetKind,
    BudgetStatus,
    Commitment,
    CommitmentKind,
    Dated,
    Description,
    DescriptionType,
    Document,
    Organisation,
    Place,
    ProjectStatus,
    ReportType,
    Role,
    Sector,
)
from field_monitoring_pipeline.data.phrases import form
from field_monitoring_pipeline.data.settings import IatiFunder
from field_monitoring_pipeline.data.tags import holds

FILES = "https://bulk-data.iatistandard.org/datasets-minimal"
# A project's public page, which needs no key.
PAGE = "https://datastore.iatistandard.org/activity/"
LANG = "{http://www.w3.org/XML/1998/namespace}lang"
# The first version of the XML reader's engine that refuses the attacks on outside XML.
SAFE_EXPAT = (2, 7, 2)
STATUSES: dict[str, ProjectStatus] = {"2": "implementation", "3": "finalisation", "4": "closed"}
# The five-digit sector code list, the one a sector is in when it names none.
DAC = "1"
DESCRIPTIONS: dict[str, DescriptionType] = {"1": "general", "2": "objectives", "3": "target groups", "4": "other"}
ROLES: dict[str, Role] = {"1": "funding", "2": "accountable", "3": "extending", "4": "implementing"}
COMMITMENTS: dict[str, CommitmentKind] = {"2": "outgoing", "11": "incoming"}
BUDGET_KINDS: dict[str, BudgetKind] = {"1": "original", "2": "revised"}
BUDGET_STATUSES: dict[str, BudgetStatus] = {"1": "indicative", "2": "committed"}
# The categories of the documents saved as reports, results and evaluations, and the type each gives the report.
REPORTS: dict[str, ReportType] = {"A08": "project results report", "A07": "evaluation"}


class _Copy(BaseModel):
    model_config = ConfigDict(frozen=True)

    # No value for a file IATI holds no copy of (772 of 13,797 listed on 29 November).
    cached_dataset_url_xml: str | None


class _File(BaseModel):
    model_config = ConfigDict(frozen=True)

    short_name: str
    reporting_org_short_name: str
    last_known_good_dataset: _Copy


class _Files(BaseModel):
    model_config = ConfigDict(frozen=True)

    datasets: tuple[_File, ...]


def listed(client: httpx2.Client) -> tuple[_File, ...]:
    if expat.version_info < SAFE_EXPAT:
        found = ".".join(map(str, expat.version_info))
        raise ValueError(f"IATI's files are read only with the XML reader's engine at 2.7.2 or later; it is {found}")
    return _Files.model_validate_json(client.get(FILES).raise_for_status().content).datasets


@dataclass(frozen=True)
class Chosen:
    identifier: str
    title: str
    record: str


@dataclass(frozen=True)
class FilesRead:
    projects: tuple[Chosen, ...]
    # Each file that failed, by its address, and each short name IATI lists no file under, with its error.
    failed: tuple[tuple[str, Exception], ...]
    # The short names of the funder's files IATI holds no copy of, which are not read.
    no_copy: tuple[str, ...]


def _text(element: ET.Element | None, lang: str | None) -> str | None:
    # The English narrative, by its own language or the project's, else the first; none when it is empty or "None".
    if element is None:
        return None
    given = [(node.get(LANG, lang), "".join(node.itertext()).strip()) for node in element.findall("narrative")]
    english = [text for language, text in given if language == "en"]
    text = (english or [text for _, text in given] or [""])[0]
    return None if text in {"", "None"} else text


def _window(today: dt.date) -> dt.date:
    # 24 months before the day; from 29 February, the 1st of March two years before.
    try:
        return today.replace(year=today.year - 2)
    except ValueError:
        return dt.date(today.year - 2, 3, 1)


def _dates(activity: ET.Element) -> dict[str | None, ET.Element]:
    # A record's dates by their type, each type's last.
    return {date.get("type"): date for date in activity.findall("activity-date")}


def _end(activity: ET.Element) -> dt.date | None:
    # The actual end, else the planned end when the actual one is absent or empty.
    dates = _dates(activity)
    return _date(dates.get("4")) or _date(dates.get("3"))


def undated(record: Activity, today: dt.date) -> str | None:
    # The reason a project that gives no end cannot be placed in the 24 months, or none when it can: by its end, or,
    # with none, by its start, since a project ends after it starts.
    if record.actual_end is not None or record.planned_end is not None:
        return None
    start = record.actual_start or record.planned_start
    if start is None:
        return "not stated: an end date; not stated: a start date"
    if on_or_after(start.date, _window(today)):
        return None
    return f"not stated: an end date; its start, {start.date}, is more than 24 months before the run's day"


def in_dac(vocabulary: str | None) -> bool:
    return (vocabulary or DAC) == DAC


def _matches(activity: ET.Element, codes: tuple[str, ...], phrases: Iterable[str]) -> bool:
    texts = [
        "".join(node.itertext())
        for path in ("title", "description", "sector")
        for node in activity.findall(f"{path}/narrative")
    ]
    text = form(" ".join(texts))
    sectors = {sector.get("code") for sector in activity.findall("sector") if in_dac(sector.get("vocabulary"))}
    return bool(sectors & set(codes)) or any(holds(text, phrase) for phrase in phrases)


def _kept(
    activity: ET.Element, identifier: str, funder: IatiFunder, phrases: tuple[str, ...], today: dt.date
) -> Chosen | None:
    status = activity.find("activity-status")
    code = None if status is None else status.get("code")
    if code not in STATUSES or not _matches(activity, funder.codes, phrases):
        return None
    try:
        end = _end(activity)
    except ValueError:
        # An end that cannot be read keeps the project: its record's reading, which reads the same date, fails it.
        pass
    else:
        if end is not None and not on_or_after(end, _window(today)):
            return None
    title = _text(activity.find("title"), activity.get(LANG)) or identifier
    # Python's writer leaves a carriage return in a text as it is, which a reader takes for a line feed; written as
    # its reference, as the file gives it, it reads back as given.
    return Chosen(identifier, title, ET.tostring(activity, encoding="unicode").replace("\r", "&#13;"))


def _one_file(
    address: str, funder: IatiFunder, phrases: tuple[str, ...], client: httpx2.Client, today: dt.date
) -> dict[str, tuple[str, Chosen | None]]:
    # Each identifier's copy in the file updated last, with its update time and what it gives: taken, or left out.
    # The file's tree is let go when this returns, before the next file is downloaded.
    root = ET.fromstring(client.get(address).raise_for_status().content)  # noqa: S314
    newest: dict[str, tuple[str, Chosen | None]] = {}
    for activity in root.iter("iati-activity"):
        reporting = activity.find("reporting-org")
        if reporting is None or reporting.get("ref") not in funder.references:
            continue
        identifier = (activity.findtext("iati-identifier") or "").strip()
        updated = activity.get("last-updated-datetime") or ""
        # A copy updated no later than the one held changes nothing, so of two updated at once the first stays.
        if identifier in newest and updated <= newest[identifier][0]:
            continue
        newest[identifier] = (updated, _kept(activity, identifier, funder, phrases, today))
    return newest


def projects(
    funder: IatiFunder, files: tuple[_File, ...], phrases: Iterable[str], client: httpx2.Client, today: dt.date
) -> FilesRead:
    phrases = tuple(phrases)
    # Each identifier's copy updated last, with what it gives: taken, or left out, so of the files read, an older
    # copy never stands in for a newer one. Update times are compared as text, whose order is their time's order
    # when both are written in one form, as each funder writes its own, except Transparency International: 55 of its
    # copies give a zone and 2 do not.
    newest: dict[str, tuple[str, Chosen | None]] = {}
    names = {each.reporting_org_short_name for each in files}
    failed: list[tuple[str, Exception]] = [
        (name, ValueError("IATI lists no file under this name")) for name in funder.publishers if name not in names
    ]
    no_copy: list[str] = []
    mine = sorted(
        (each for each in files if each.reporting_org_short_name in funder.publishers), key=lambda each: each.short_name
    )
    for each in mine:
        if (address := each.last_known_good_dataset.cached_dataset_url_xml) is None:
            no_copy.append(each.short_name)
            continue
        try:
            found = _one_file(address, funder, phrases, client, today)
        except (*DOWNLOAD_FAILURES, ET.ParseError) as error:
            failed.append((address, error))
            continue
        # The copy updated later wins; of two updated at once, the earlier file's stays.
        for identifier, (updated, chosen) in found.items():
            if identifier not in newest or updated > newest[identifier][0]:
                newest[identifier] = (updated, chosen)
    return FilesRead(tuple(each for _, each in newest.values() if each is not None), tuple(failed), tuple(no_copy))


def _line(element: ET.Element) -> str:
    # The field written out as one plain line: each part's name, its attributes and its text.
    parts: list[str] = []
    for node in element.iter():
        attributes = "".join(f' {name.rpartition("}")[2]}="{value}"' for name, value in node.attrib.items())
        text = " ".join((node.text or "").split())
        parts.append(f"{node.tag}{attributes}" + (f": {text}" if text else ""))
    return "; ".join(parts)


def _code[T](table: dict[str, T], code: str | None, what: str) -> T:
    if code not in table:
        raise ValueError(f"the record gives {what} the code {code!r}, which this reading does not know")
    return table[code]


def _given(value: str | None, what: str, element: ET.Element) -> str:
    if not value:
        raise ValueError(f"the record gives {what}: {_line(element)}")
    return value


def _date(element: ET.Element | None) -> dt.date | None:
    date = None if element is None else element.get("iso-date")
    return None if not date else dt.date.fromisoformat(date[:10])


def _number(text: str | None, element: ET.Element) -> Decimal:
    try:
        return Decimal((text or "").strip())
    except InvalidOperation:
        raise ValueError(f"the record gives {text!r}, which is not a number, in: {_line(element)}") from None


def _money(element: ET.Element, default: str | None) -> tuple[Decimal, str]:
    value = element.find("value")
    if value is None or not (currency := value.get("currency") or default):
        raise ValueError(f"the record gives a value with no currency: {_line(element)}")
    return _number(value.text, element), currency


def _organisations(activity: ET.Element, lang: str | None) -> tuple[Organisation, ...]:
    # Each organisation once, by its reference and name, with every role it is given.
    found: dict[tuple[str | None, str | None], list[ET.Element]] = {}
    for each in activity.findall("participating-org"):
        reference = each.get("ref")
        found.setdefault((None if reference in {None, "", "null"} else reference, _text(each, lang)), []).append(each)
    return tuple(
        Organisation(
            line=" | ".join(_line(each) for each in given),
            name=name,
            reference=reference,
            roles=tuple(dict.fromkeys(_code(ROLES, each.get("role"), "a role") for each in given)),
        )
        for (reference, name), given in found.items()
    )


def activity(record: str) -> Activity:
    root = ET.fromstring(record)  # noqa: S314
    lang, currency = root.get(LANG), root.get("default-currency")
    dates = _dates(root)

    def dated(kind: str) -> Dated | None:
        element = dates.get(kind)
        day = _date(element)
        return None if element is None or day is None else Dated(line=_line(element), date=day)

    descriptions = tuple(
        Description(
            line=_line(each),
            type=None if each.get("type") is None else _code(DESCRIPTIONS, each.get("type"), "a description"),
            text=text,
        )
        for each in root.findall("description")
        if (text := _text(each, lang)) is not None
    )
    places = tuple(
        Place(
            line=_line(each),
            kind="country" if each.tag == "recipient-country" else "region",
            code=_given(each.get("code"), "a place with no code", each),
            name=_text(each, lang),
            percentage=None if each.get("percentage") is None else _number(each.get("percentage"), each),
        )
        for each in root
        if each.tag in {"recipient-country", "recipient-region"}
    )
    sectors = tuple(
        Sector(
            line=_line(each),
            vocabulary=each.get("vocabulary"),
            code=_given(each.get("code"), "a sector with no code", each),
            name=_text(each, lang),
        )
        for each in root.findall("sector")
    )
    commitments: list[Commitment] = []
    for each in root.findall("transaction"):
        kind = each.find("transaction-type")
        if kind is not None and kind.get("code") in COMMITMENTS:
            value, money = _money(each, currency)
            day = _date(each.find("transaction-date"))
            if day is None:
                raise ValueError(f"the record gives a commitment with no date: {_line(each)}")
            commitments.append(
                Commitment(
                    line=_line(each), kind=COMMITMENTS[kind.get("code") or ""], value=value, date=day, currency=money
                )
            )
    budgets: list[Budget] = []
    for each in [] if any(each.kind == "outgoing" for each in commitments) else root.findall("budget"):
        value, money = _money(each, currency)
        budgets.append(
            Budget(
                line=_line(each),
                kind=None if each.get("type") is None else _code(BUDGET_KINDS, each.get("type"), "a budget"),
                status=None
                if each.get("status") is None
                else _code(BUDGET_STATUSES, each.get("status"), "a budget's status"),
                value=value,
                currency=money,
                start=_date(each.find("period-start")),
                end=_date(each.find("period-end")),
            )
        )
    documents = tuple(
        Document(
            line=_line(each),
            url=_given(each.get("url"), "a document with no address", each),
            category=_given(
                next((category.get("code") for category in each.findall("category")), None),
                "a document with no category",
                each,
            ),
            format=each.get("format"),
            title=_text(each.find("title"), lang),
        )
        for each in root.findall("document-link")
    )
    status = root.find("activity-status")
    title = _text(root.find("title"), lang)
    if title is None:
        raise ValueError("the record gives no title")
    return Activity(
        title=title,
        descriptions=descriptions,
        status=_code(STATUSES, None if status is None else status.get("code"), "its status"),
        planned_start=dated("1"),
        actual_start=dated("2"),
        planned_end=dated("3"),
        actual_end=dated("4"),
        places=places,
        sectors=sectors,
        organisations=_organisations(root, lang),
        commitments=tuple(commitments),
        budgets=tuple(budgets),
        documents=documents,
    )


def link(identifier: str) -> str:
    # An identifier can hold a space or an apostrophe, which the address gives encoded.
    return PAGE + quote(identifier)


def reports(record: Activity) -> tuple[Document, ...]:
    # The results and evaluations a project links, each once. A link the record declares a picture, such as an
    # organisation's logo, is not a report; a link that declares no format is kept.
    return tuple(
        {
            each.url: each
            for each in record.documents
            if each.category in REPORTS and not (each.format or "").startswith("image/")
        }.values()
    )


def report_type(category: str) -> ReportType:
    # The type a linked document's category gives its report; a category of another kind fails the report.
    return _code(REPORTS, category, "a document's category")


def download(address: str) -> str:
    # A Google Drive file or Sheet is read through its download or export address; any other link as given.
    if found := re.match(r"https://drive\.google\.com/file/d/([^/?#]+)", address):
        return f"https://drive.google.com/uc?export=download&id={found[1]}"
    if found := re.match(r"(https://docs\.google\.com/spreadsheets/d/[^/?#]+)", address):
        return f"{found[1]}/export?format=xlsx"
    return address
