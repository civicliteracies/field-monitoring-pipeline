"""Write the RSS feed from the call cards and the report cards.

One entry per card, calls before reports, each kind in the order of its cards' names. A call's entry holds the
title with the closing date, a link to the card on github.com, the summary, one category for each of its topics
and one for each mark they carry, primary before secondary, told apart by their RSS `domain`, and the call's code
as its identity. A report's entry holds the title with the day it was published, the link to its card, a summary
written from three of its facts (the organisation, who it was for and the results), its categories as a call's
are, and the report's code as its identity. A fact the report does not give is written "not stated", as on its
card. No date of the build goes in, so the same cards give the same file.
"""

# The checker refuses this module by name because its readers are unsafe on XML from outside; here it only writes.
import xml.etree.ElementTree as ET  # noqa: S405
from typing import get_args

from field_monitoring_pipeline.data.fetch import code
from field_monitoring_pipeline.data.models import Call, Mark, Report
from field_monitoring_pipeline.presentation.write import call_facts, published, report_facts, stated

TITLE = "Fieldbook"
DESCRIPTION = "Funding calls and reports Fieldbook has found, one entry per card"
REPOSITORY = "https://github.com/civicliteracies/field-monitoring-pipeline"
ARCHIVE = f"{REPOSITORY}/tree/data"
# The data folder on the `data` branch, as github.com shows it.
FILES = f"{REPOSITORY}/blob/data/data/"
# The marks in the order the type names them, whatever the order of a card's topics.
MARKS: tuple[Mark, ...] = get_args(Mark.__value__)
# The facts a report's summary is written from, by their names.
SUMMARY = ("organisation", "audience", "results")


def address(path: str) -> str:
    # The web address of a file kept under the data folder, such as a card or the log, by its path there.
    return FILES + path


def _title(call: Call) -> str:
    # The deadline as the card gives it: its day, or that the call stays open.
    shown = call_facts(call)["deadline"].value
    closes = shown if call.deadline.date is None else f"closes {shown}"
    return f"{call.title} ({closes})"


def _report_title(report: Report) -> str:
    day = published(report)
    told = f"published: {stated(day)}" if day is None else f"published {day}"
    return f"{report.title} ({told})"


def _summary(report: Report) -> str:
    facts = report_facts(report)
    told = (facts[name] for name in SUMMARY)
    return " ".join(f"{fact.label}: {stated(fact.value).rstrip('.')}." for fact in told)


def _categories(record: Call | Report) -> list[tuple[str, str]]:
    marks = {topic.mark for topic in record.topics}
    return [("topic", topic.name) for topic in record.topics] + [("mark", mark) for mark in MARKS if mark in marks]


def _entry(channel: ET.Element, path: str, record: Call | Report, title: str, description: str) -> None:
    item = ET.SubElement(channel, "item")
    for name, text in (("title", title), ("link", address(path)), ("description", description)):
        ET.SubElement(item, name).text = text
    for domain, text in _categories(record):
        ET.SubElement(item, "category", domain=domain).text = text
    ET.SubElement(item, "guid", isPermaLink="false").text = code(record.identifier)


def feed(calls: list[tuple[str, Call]], reports: list[tuple[str, Report]]) -> str:
    rss = ET.Element("rss", version="2.0")
    channel = ET.SubElement(rss, "channel")
    for name, text in (("title", TITLE), ("link", ARCHIVE), ("description", DESCRIPTION)):
        ET.SubElement(channel, name).text = text
    for path, call in calls:
        _entry(channel, path, call, _title(call), call.summary.value)
    for path, report in reports:
        _entry(channel, path, report, _report_title(report), _summary(report))
    ET.indent(rss)
    return ET.tostring(rss, encoding="unicode", xml_declaration=True) + "\n"
