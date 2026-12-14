"""Define the typed shapes of the two lists the run reads: the topic list and the watch list.

The topic list gives each topic, under its name, the words the page shows it by, its mark, the words that also
count for it, and the examples and note the page's help gives it; and four lists the topic check reads: the weak
words, the names that cancel a match, the words of other sectors and the names not matched as phrases; and three it
reads for funded projects only: the general words, the starts of the sector codes of CLI's field and the codes
whose names it leaves out. Each of the seven is required, and so are the words each topic is shown by, which are
never only spaces. It refuses
any other mark and any key it does not know, a weak or general word that is not one of its phrases, an example
that is not one of its own topic's other phrases or is given twice, and a name not matched that is not a topic's
name, however the list is made. Its phrases are each topic's name and words, without the names not matched, each
with its topic and whether it is weak. A topic's name is its key in the list, the one a card keeps.

The watch list maps each source's id to its entry: its name, its address, its route, the kind of item its
route serves and the topics it names; a funder's entry has no address and no topics, since IATI lists every
funder's files at one address. The EU route takes its search words. The four report routes serve reports or
strategies, and each entry says which: the WordPress and feed routes take the first day an item may be dated;
the list page route, which also serves events, takes the path its links start with; and the links route takes
its links, each an address with, when one is written, the title its card or record carries. The one-event
route serves events, from a page that shows one event at a time, and takes the event's name. IATI's route
serves funded projects and takes the funder's references, the short names its files are listed under and the
sector codes for which a project with no phrase of the topic list is still taken and checked. Each run is
given the entries of its kind, typed by their route. It refuses an entry with a required field missing, a
field added, a route it does not know or a kind its route does not serve; the topics may be left out, and the
kind need not be written for a route that serves one kind only: a call source, a page that shows one event at
a time and an IATI funder.
"""

import datetime as dt
from collections.abc import Mapping
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from field_monitoring_pipeline.data.models import Mark, Paged
from field_monitoring_pipeline.data.phrases import Phrase, form


class TopicEntry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # The words the page shows the topic by, never only spaces; its name is its key in the list.
    shown: Annotated[str, Field(pattern=r"\S")]
    mark: Mark
    words: tuple[str, ...] = ()
    # A few of its other phrases, which the page's help names as examples after its name, and what the help says
    # before its rule.
    examples: tuple[str, ...] = ()
    note: str = ""


class TopicList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    weak_words: tuple[str, ...]
    cancelling_names: tuple[str, ...]
    other_sectors: tuple[str, ...]
    names_not_matched: tuple[str, ...]
    # Read for a funded project only: the words that need a second phrase on a project coded in another sector,
    # the starts of the codes of CLI's field, and the codes whose names its head leaves out.
    general_words: tuple[str, ...]
    field_prefixes: tuple[str, ...]
    codes_not_named: tuple[str, ...]
    topics: Mapping[str, TopicEntry]

    def named(self, name: str) -> tuple[str, ...]:
        # A topic's name as one of its phrases: none for a name not matched.
        return () if name in self.names_not_matched else (name,)

    def phrases(self) -> tuple[Phrase, ...]:
        weak = {form(word) for word in self.weak_words}
        return tuple(
            Phrase(text=phrase, topic=name, weak=form(phrase) in weak)
            for name, entry in self.topics.items()
            for phrase in (*self.named(name), *entry.words)
        )

    @model_validator(mode="after")
    def _matchable(self) -> Self:
        known = {form(phrase.text) for phrase in self.phrases()}
        if unknown := sorted(word for word in self.weak_words if form(word) not in known):
            raise ValueError(f"the topic list's weak words that are not phrases of the list: {', '.join(unknown)}")
        if unknown := sorted(word for word in self.general_words if form(word) not in known):
            raise ValueError(f"the topic list's general words that are not phrases of the list: {', '.join(unknown)}")
        # An example is one of its topic's words, given once, and not its name when that is one of its phrases,
        # which the help then names beside them.
        if unknown := sorted(
            f"{name}: {example}"
            for name, entry in self.topics.items()
            for at, example in enumerate(entry.examples)
            if form(example) not in {form(word) for word in entry.words}
            or form(example) in {form(given) for given in (*self.named(name), *entry.examples[:at])}
        ):
            raise ValueError(
                f"the topic list's examples that are not other phrases of their own topic, or given twice: "
                f"{', '.join(unknown)}"
            )
        if unknown := sorted(set(self.names_not_matched) - set(self.topics)):
            raise ValueError(f"the topic list's names not matched that are not topics' names: {', '.join(unknown)}")
        return self


class _Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    url: str
    topics: tuple[str, ...] = ()


class EuSearch(_Entry):
    how: Literal["eu-search"]
    kind: Literal["calls"] = "calls"
    words: tuple[str, ...]


class EitiPage(_Entry):
    how: Literal["eiti-page"]
    kind: Literal["calls"] = "calls"


class WordpressPosts(_Entry):
    how: Literal["report-wordpress"]
    kind: Literal["reports", "strategies"]
    since: dt.date


class Feed(_Entry):
    how: Literal["report-feed"]
    kind: Literal["reports", "strategies"]
    since: dt.date


class ListPage(_Entry):
    how: Literal["report-page"]
    kind: Literal["reports", "strategies", "events"]
    path: str


class Link(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    url: str
    # Written by hand when the file's own title is not its real one; left out, the file gives it.
    title: str | None = None


class Links(_Entry):
    how: Literal["report-links"]
    kind: Literal["reports", "strategies"]
    links: tuple[Link, ...]


class EventPage(_Entry):
    # A page that shows one event at a time, under one address for every edition.
    how: Literal["event-page"]
    kind: Literal["events"] = "events"
    # The event's name, written once: the page's own title is the site's, not the event's.
    title: str


class IatiFunder(BaseModel):
    # No address and no topics: IATI lists every funder's files at one address.
    model_config = ConfigDict(extra="forbid", frozen=True)

    name: str
    how: Literal["iati-bulk"]
    kind: Literal["projects"] = "projects"
    # The funder's references as its projects name their reporting organisation, and the short names its files
    # are listed under.
    references: Annotated[tuple[str, ...], Field(min_length=1)]
    publishers: Annotated[tuple[str, ...], Field(min_length=1)]
    # The sector codes for which a project with no phrase of the topic list is still taken and checked.
    codes: tuple[str, ...]


# The entries read by a route that gives each item's link: every route but IATI's.
type Route = EuSearch | EitiPage | WordpressPosts | Feed | ListPage | Links | EventPage
type Source = Annotated[Route | IatiFunder, Field(discriminator="how")]


class WatchList(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    source: Mapping[str, Source]

    def routes(self, kind: Paged) -> dict[str, Route]:
        return {
            name: entry
            for name, entry in self.source.items()
            if not isinstance(entry, IatiFunder) and entry.kind == kind
        }

    def funders(self) -> dict[str, IatiFunder]:
        return {name: entry for name, entry in self.source.items() if isinstance(entry, IatiFunder)}
