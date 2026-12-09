"""Each kind's words: what its saved items' rows say, what a read item of the kind leaves, and how the run's
printed lines count it.
"""

from dataclasses import dataclass
from typing import Literal

from field_monitoring_pipeline.data.models import Held, Kind

# The word a saved item's row holds, one for each kind.
type SavedWord = Literal["saved", "report saved", "strategy saved", "project saved", "event saved"]
# The word a read item's row holds: a card for a call, a report or an event, a record for a strategy or a funded
# project.
type Written = Literal["card written", "record written"]
# The same, as the run's printed lines count it.
type Printed = Literal["cards written", "records written"]
# The rows that say an item was read with no file written: set aside by the topic check; for an event, ended,
# with no start date stated, or, for a page that shows one event at a time, its edition carded by this reading
# or by an earlier one; for a funded project, giving no end and no start within the 24 months.
type Finished = Literal["set aside", "ended", "no date stated", "edition carded", "edition already carded"]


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
