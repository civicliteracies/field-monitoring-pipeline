"""Where the text of a report was read from, and how that copy is kept.

A report is read from its own saved copy, or, when its instructions word says it was found in a document already
held, from that document's copy. The copy is the one saved by the source its card was written from, as the log's
row for that card names it. `read_from` reads the log once, however many reports it is asked about. A copy that no
saved row names, or saved rows whose copies are of more than one kind, is refused, naming what was found.
"""

from collections.abc import Callable
from pathlib import Path

from field_monitoring_pipeline.data.layout import layout
from field_monitoring_pipeline.data.models import Held, Kind, Report
from field_monitoring_pipeline.data.reports import found_in_held
from field_monitoring_pipeline.data.store import Copy, Saved, found_mark, rows, saved_in, stored_as


def found_at(identifier: str, kind: Kind) -> tuple[str, int]:
    # The identifier of the held document an item of the kind was found in, and the item's order, as `found_item`
    # wrote them; an identifier that does not end in the mark and an order is refused.
    document, mark, order = identifier.rpartition(found_mark(kind))
    if not (mark and order.isdigit()):
        raise ValueError(f"{identifier} names no document it was found in")
    return document, int(order)


def read_from(data: Path) -> Callable[[Report], Copy]:
    logged = rows(data)
    holds: tuple[Held, ...] = layout("reports").holds
    kinds: dict[str, list[tuple[Held, Saved]]] = {}
    every: tuple[Held, ...] = ("reports", *holds)
    for held in every:
        for item in saved_in(logged, held):
            kinds.setdefault(item.identifier, []).append((held, item))
    # Each card row, by its source and identifier. The word is every carded kind's, so a row is the report's own
    # only when its source saved the copy the report was read from.
    written = {(row["source"], row["identifier"]) for row in logged if row["status"] == layout("reports").written}

    def copy(report: Report) -> Copy:
        found = found_in_held(report.instructions)
        read = found_at(report.identifier, "reports")[0] if found else report.identifier
        wanted: tuple[Held, ...] = holds if found else ("reports",)
        held_rows: list[tuple[Held, Saved]] = [(kind, item) for kind, item in kinds.get(read, []) if kind in wanted]
        # The copies of the sources the report's card rows name; a report with no card row keeps every copy.
        chosen = [each for each in held_rows if (each[1].source, report.identifier) in written] or held_rows
        given: list[tuple[str, Copy]] = sorted({(item.source, stored_as(data, kind, item)) for kind, item in chosen})
        if not given:
            raise ValueError(f"no copy of {read} is saved")
        if len({each for _, each in given}) > 1:
            named = "; ".join(f"{each} in {source}" for source, each in given)
            raise ValueError(f"{read} is saved as copies of more than one kind: {named}")
        return given[0][1]

    return copy
