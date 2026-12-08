import datetime as dt
import json
from typing import TYPE_CHECKING

import pytest

from field_monitoring_pipeline.data.extract import prepare
from field_monitoring_pipeline.data.models import Deadline
from field_monitoring_pipeline.data.reading import read
from tests.samples import BOARD, EITI_CALL, EITI_REPLY, EXTRACTIVES, OFFER, VIEWS, keeping, model

if TYPE_CHECKING:
    import httpx2


def test_an_eiti_call_is_read_from_its_page_alone_with_the_topics_it_is_given() -> None:
    seen: list[httpx2.Request] = []
    with model(EITI_REPLY, seen=seen) as client:
        call, notes = read(prepare(EITI_CALL, OFFER, EXTRACTIVES), "the key", client, keeping([], seen))
    [sent] = json.loads(seen[0].read())["messages"]
    source = sent["content"].split("-----BEGIN SOURCE TEXT-----\n")[1]
    assert source.startswith(
        "Title: Example 2027 EITI Validation: call for views on stakeholder engagement\n"
        "Opening date: not stated\n"
        "Deadline: 2027-01-01\n"
        "Budget: not stated\n"
        "Example 2027 EITI Validation: call for views on stakeholder engagement | EITI Home Countries "
    )
    assert BOARD in source
    assert "Subscribe to our newsletter" in source
    assert "dataLayer" not in source
    assert "baseUrl" not in source
    assert "color: red" not in source
    assert (call.identifier, call.link, call.title) == (VIEWS, VIEWS, EITI_CALL.title)
    assert (call.opening, call.budget) == (None, None)
    assert call.deadline == Deadline(date=dt.date(2027, 1, 1), quote="Deadline: 2027-01-01", found=True)
    assert call.summary.found
    assert call.topics == EXTRACTIVES
    assert notes == [
        "opening date: empty, because this source's page has no field for it",
        "budget: empty, because this source's page has no field for it",
        "who can apply: empty, because the model marked it not stated",
        "where: empty, because the model marked it not stated",
    ]


@pytest.mark.parametrize(
    ("page", "error"),
    [
        pytest.param(OFFER.replace(b"<time ", b"<span "), "exactly one closing date; it holds 0", id="no closing date"),
        pytest.param(OFFER.replace(b"</dd>", b'<time datetime="2027-02-01">x</time></dd>'), "it holds 2", id="two"),
        pytest.param(
            OFFER.replace(b"2027-01-01T", b"1 Jan 2027T"),
            "the page's closing date cannot be read: '1 Jan 2027T12:00:00Z'",
            id="not a date",
        ),
        pytest.param(OFFER.replace(b"Example", "Exemplé".encode("latin-1")), "can't decode", id="not UTF-8"),
    ],
)
def test_a_page_that_is_not_a_call_fails_its_reading_before_any_request(page: bytes, error: str) -> None:
    seen: list[httpx2.Request] = []
    with model(seen=seen) as client, pytest.raises(ValueError, match=error):
        read(prepare(EITI_CALL, page, EXTRACTIVES), "the key", client, keeping([], seen))
    assert seen == []
