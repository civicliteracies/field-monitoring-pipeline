import re
import tomllib
from typing import Any

import pytest
from pydantic import BaseModel, ValidationError

from field_monitoring_pipeline.data.settings import EuSearch, EventPage, TopicEntry, TopicList, WatchList

ENTRY: dict[str, Any] = {"shown": "AI and civic life", "mark": "primary", "words": ["AI"]}
# Every list the topic list holds, each empty, taken from the record itself.
LISTS: dict[str, Any] = {name: [] for name in TopicList.model_fields if name != "topics"}


@pytest.mark.parametrize(
    ("shape", "known"), [(TopicEntry, ENTRY), (TopicList, LISTS | {"topics": {"AI-and-civic": ENTRY}})]
)
def test_a_topic_list_key_it_does_not_know_is_refused(shape: type[BaseModel], known: dict[str, Any]) -> None:
    shape.model_validate(known)
    with pytest.raises(ValidationError):
        shape.model_validate(known | {"added": "x"})


@pytest.mark.parametrize(
    ("lists", "refusal"),
    [
        pytest.param(
            {"weak_words": ["open data", "Artificial-Intelligence", "civil society"]},
            "weak words that are not phrases of the list: civil society, open data",
            id="a weak word that is no phrase",
        ),
        pytest.param(
            {"weak_words": ["governance"], "names_not_matched": ["governance"]},
            "weak words that are not phrases of the list: governance",
            id="a weak word that is a name not matched",
        ),
        pytest.param(
            {"general_words": ["artificial intelligence", "privacy"]},
            "general words that are not phrases of the list: privacy",
            id="a general word that is no phrase",
        ),
        pytest.param(
            {"names_not_matched": ["governance", "state", "journalism"]},
            "names not matched that are not topics' names: journalism, state",
            id="a name not matched that is no topic's name",
        ),
    ],
)
def test_a_word_the_check_cannot_match_is_refused_naming_it(lists: dict[str, Any], refusal: str) -> None:
    topics = {
        "AI-and-civic": ENTRY | {"words": ["artificial intelligence"]},
        "governance": {"shown": "Governance", "mark": "secondary"},
    }
    TopicList.model_validate(LISTS | {"names_not_matched": ["governance"], "topics": topics})
    # The sentence is followed by the error's type, so a name left off its end would fail.
    with pytest.raises(ValidationError, match=re.escape(f"{refusal} [type=value_error")):
        TopicList.model_validate(LISTS | lists | {"topics": topics})


def test_a_topic_without_the_words_it_is_shown_by_is_refused() -> None:
    with pytest.raises(ValidationError, match="shown"):
        TopicEntry.model_validate({"mark": "primary"})
    # Words of only spaces would show the topic by nothing.
    for blank in ("", " ", "\t \n"):
        with pytest.raises(ValidationError, match="shown"):
            TopicEntry.model_validate(ENTRY | {"shown": blank})


def test_an_example_that_is_not_another_phrase_of_its_own_topic_or_is_given_twice_is_refused_naming_it() -> None:
    def listed(examples: list[str], name: str = "governance", *, matched: bool = True) -> dict[str, Any]:
        governance = {"shown": "Governance", "mark": "secondary", "words": ["good governance", name.replace("-", " ")]}
        topics = {"AI-and-civic": ENTRY, name: governance | {"examples": examples}}
        return LISTS | {"names_not_matched": [] if matched else [name], "topics": topics}

    assert TopicList.model_validate(listed(["Good-Governance"])).topics["governance"].examples == ("Good-Governance",)
    # A name not matched is no phrase of its topic, so the help does not name it and it can be an example when it is
    # also one of the topic's words.
    unmatched = TopicList.model_validate(listed(["governance"], matched=False))
    assert unmatched.topics["governance"].examples == ("governance",)
    assert (unmatched.named("governance"), unmatched.named("AI-and-civic")) == ((), ("AI-and-civic",))
    # "AI" is a phrase of the list, but of another topic; "governance" is the topic's name, a phrase of its own that
    # the help names beside its examples; "good governance" is given twice, once in other letters.
    refusal = (
        "examples that are not other phrases of their own topic, or given twice: governance: AI, "
        "governance: Good-Governance, governance: governance"
    )
    with pytest.raises(ValidationError, match=re.escape(f"{refusal} [type=value_error")):
        TopicList.model_validate(listed(["good governance", "governance", "AI", "Good-Governance"]))
    # A name written with a hyphen is the phrase with a space.
    with pytest.raises(ValidationError, match=re.escape("given twice: public-governance: public governance [")):
        TopicList.model_validate(listed(["public governance"], "public-governance"))


def test_a_topic_entry_mark_other_than_the_two_is_refused() -> None:
    with pytest.raises(ValidationError, match="mark"):
        TopicEntry.model_validate(ENTRY | {"mark": "Secondary"})


SOURCE: dict[str, Any] = {"name": "EU", "url": "https://example.org/search", "how": "eu-search", "words": ["democracy"]}
EITI_SOURCE: dict[str, Any] = {"name": "EITI", "url": "https://eiti.org/consultancy-opportunities", "how": "eiti-page"}
WATCH = """
[source.eu-funding-tenders]
name = "EU"
url = "https://example.org/search"
how = "eu-search"
words = ["democracy"]
"""


@pytest.mark.parametrize(("shape", "known"), [(EuSearch, SOURCE), (WatchList, {"source": {"eu": SOURCE}})])
def test_a_watch_list_key_it_does_not_know_is_refused(shape: type[BaseModel], known: dict[str, Any]) -> None:
    shape.model_validate(known)
    with pytest.raises(ValidationError, match="added"):
        shape.model_validate(known | {"added": "x"})


@pytest.mark.parametrize("field", list(SOURCE))
def test_a_watch_list_entry_without_a_field_of_its_route_is_refused(field: str) -> None:
    with pytest.raises(ValidationError, match=field):
        WatchList.model_validate({"source": {"eu": {name: value for name, value in SOURCE.items() if name != field}}})


FUNDER: dict[str, Any] = {
    "name": "A funder",
    "how": "iati-bulk",
    "references": ["XM-1"],
    "publishers": ["pub"],
    "codes": ["15153"],
}


@pytest.mark.parametrize(
    "added", [{"url": "https://example.org/files"}, {"topics": ["civic-tech"]}], ids=["a link", "topics"]
)
def test_a_funder_entry_loads_with_neither_a_link_nor_topics_and_is_refused_with_either(added: dict[str, Any]) -> None:
    # IATI lists every funder's files at one address, and a funded project's topics come from its own text.
    WatchList.model_validate({"source": {"funder": FUNDER}})
    with pytest.raises(ValidationError, match=next(iter(added))):
        WatchList.model_validate({"source": {"funder": FUNDER | added}})


def test_a_route_it_does_not_know_is_refused() -> None:
    with pytest.raises(ValidationError, match="'eu-search', 'eiti-page'"):
        WatchList.model_validate({"source": {"eu": SOURCE | {"how": "page"}}})


@pytest.mark.parametrize(
    ("entry", "refusal"),
    [
        pytest.param({"url": EITI_SOURCE["url"], "how": "eiti-page"}, "name", id="no name"),
        pytest.param({"name": "EITI", "how": "eiti-page"}, "url", id="no url"),
        pytest.param(EITI_SOURCE | {"words": ["democracy"]}, "words", id="words"),
        pytest.param(EITI_SOURCE | {"added": "x"}, "added", id="an unknown key"),
    ],
)
def test_an_eiti_entry_that_breaks_its_route_s_rules_is_refused(entry: dict[str, Any], refusal: str) -> None:
    WatchList.model_validate({"source": {"eiti": EITI_SOURCE}})
    with pytest.raises(ValidationError, match=refusal):
        WatchList.model_validate({"source": {"eiti": entry}})


@pytest.mark.parametrize(
    "text", ["", WATCH.replace("[source.", "[sources.")], ids=["an empty file", "a misspelt table name"]
)
def test_a_watch_list_without_its_source_table_is_refused(text: str) -> None:
    with pytest.raises(ValidationError, match="\nsource\n  Field required"):
        WatchList.model_validate(tomllib.loads(text))


def test_the_watch_list_keeps_its_order_and_a_source_written_twice_is_refused() -> None:
    watch = WatchList.model_validate(tomllib.loads(WATCH + WATCH.replace("eu-funding-tenders", "second")))
    assert list(watch.source) == ["eu-funding-tenders", "second"]
    assert watch.source["second"] == EuSearch.model_validate(SOURCE)
    with pytest.raises(tomllib.TOMLDecodeError, match="eu-funding-tenders"):
        tomllib.loads(WATCH + WATCH)


EVENT_PAGE: dict[str, Any] = {"name": "Summit page", "url": "https://example.org/summit/", "how": "event-page"}


def test_an_event_page_entry_is_an_events_source_and_needs_the_event_s_name() -> None:
    # The page's own title is the site's, so the watch list names the event.
    [source] = WatchList.model_validate({"source": {"summit": EVENT_PAGE | {"title": "Summit"}}}).source.values()
    assert isinstance(source, EventPage)
    assert (source.kind, source.title) == ("events", "Summit")
    with pytest.raises(ValidationError, match="title"):
        WatchList.model_validate({"source": {"summit": EVENT_PAGE}})
