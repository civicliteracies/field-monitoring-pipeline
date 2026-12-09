from decimal import Decimal
from typing import get_args

import pytest

from field_monitoring_pipeline.data import iati
from field_monitoring_pipeline.data.models import Activity, DescriptionType
from tests.samples_projects import project, recorded


def read(identifier: str) -> Activity:
    records = {each.identifier: each.record for _, found in recorded().values() for each in found.projects}
    return iati.activity(records[identifier])


def commitments(record: Activity) -> list[tuple[str, Decimal, str]]:
    return [(each.kind, each.value, each.currency) for each in record.commitments]


def test_commitments_are_copied_as_given_with_each_kind_a_negative_value_and_the_project_s_currency() -> None:
    assert commitments(read("DAC-1601-OPP1186191")) == [
        ("outgoing", Decimal("2151265.00"), "USD"),
        ("outgoing", Decimal("99475.00"), "USD"),
    ]
    assert commitments(read("XM-DAC-301-2-110327-001")) == [
        ("outgoing", Decimal("50000.00"), "CAD"),
        ("incoming", Decimal("50000.00"), "CAD"),
    ]
    assert commitments(read("NL-KVK-41198677-00.0210")) == [("incoming", Decimal("2596279.18"), "EUR")]
    assert ("outgoing", Decimal("-25607.00"), "USD") in commitments(read("DAC-1601-OPP1191140"))
    # Hewlett's values name no currency: the project's own is taken.
    assert commitments(read("US-EIN-941655673-2024-04222-GRA")) == [("outgoing", Decimal(500000), "USD")]


def test_budgets_are_copied_with_their_kind_and_status_or_none_for_a_project_with_no_outgoing_commitment() -> None:
    def budgets(identifier: str) -> list[tuple[str | None, str | None]]:
        return [(each.kind, each.status) for each in read(identifier).budgets]

    assert budgets("XM-DAC-301-2-110551-002") == [
        ("original", "committed"),
        ("revised", "committed"),
        ("revised", "committed"),
    ]
    assert budgets("XM-DAC-VR13598B-Core") == [("original", "indicative"), ("original", "committed")]
    assert budgets("NL-KVK-41198677-00.0210") == [(None, None)] * 3
    budget = '<budget type="1" status="2"><value currency="EUR">5</value></budget>'
    outgoing = '<transaction><transaction-type code="2"/><transaction-date iso-date="2025-01-01"/><value currency="EUR">5</value></transaction>'
    assert iati.activity(project("x", more=budget + outgoing)).budgets == ()
    assert len(iati.activity(project("x", more=budget)).budgets) == 1


def test_descriptions_titles_organisations_and_places_are_copied_in_each_measured_shape() -> None:
    assert [each.type for each in read("US-EIN-82-3941326-1561").descriptions] == [None]
    # Hewlett's description is the word "None": it has no entry.
    assert read("US-EIN-941655673-2024-04222-GRA").descriptions == ()
    assert read("XM-DAC-301-2-110551-002").title == "Lab for the Ethics, Policy and Scaling of Responsible AI (LEPSAI)"
    # Its name is given in French only.
    assert "Université Virtuelle du Burkina Faso" in {
        each.name for each in read("XM-DAC-301-2-110471-001").organisations
    }
    access = next(each for each in read("XM-DAC-301-2-110327-001").organisations if each.name == "Access Now")
    assert (access.reference, access.roles) == (None, ("accountable", "implementing"))
    unnamed = [each for each in read("NL-KVK-41198677-00.0148").organisations if each.name is None]
    assert [(each.reference, each.roles) for each in unnamed] == [(None, ("implementing",))]
    places = read("DAC-1601-INV-072823").places
    assert [(each.kind, each.code, each.name, each.percentage) for each in places] == [
        ("region", "289", None, Decimal("65.0")),
        ("region", "998", None, Decimal("35.0")),
    ]
    alone = read("NL-KVK-41198677-AFGO_FUND-XM-DAC-7-PPR-4000002563-Netherlands")
    assert (alone.commitments, alone.places) == ((), ())


# IATI's DescriptionType code list, written out by hand: 1 General, 2 Objectives, 3 Target Groups, 4 Other.
CODE_LIST: dict[str, DescriptionType] = {"1": "general", "2": "objectives", "3": "target groups", "4": "other"}


def test_each_description_type_is_read_from_its_code() -> None:
    given = "".join(
        f'<description type="{code}"><narrative>{kind}</narrative></description>' for code, kind in CODE_LIST.items()
    )
    read_back = iati.activity(project("x", more=given)).descriptions
    assert [(each.type, each.text) for each in read_back] == [(kind, kind) for kind in CODE_LIST.values()]
    assert sorted(CODE_LIST.values()) == sorted(get_args(DescriptionType.__value__))


def test_a_field_s_line_has_its_spaces_tidied() -> None:
    given = (
        '<budget type="1" status="2"><period-start iso-date="2025-01-01">\n  first\n    year\n</period-start>'
        '<value currency="EUR">5</value></budget>'
    )
    [budget] = iati.activity(project("x", more=given)).budgets
    assert budget.line == (
        'budget type="1" status="2"; period-start iso-date="2025-01-01": first year; value currency="EUR": 5'
    )


@pytest.mark.parametrize("reference", ["null", ""])
def test_an_organisation_s_reference_given_as_null_or_empty_is_none(reference: str) -> None:
    given = f'<participating-org ref="{reference}" role="4"><narrative>Org</narrative></participating-org>'
    [organisation] = iati.activity(project("x", more=given)).organisations
    assert organisation.reference is None


def test_a_project_s_results_and_evaluations_are_its_reports_each_once() -> None:
    found = iati.reports(read("NL-KVK-41198677-00.0148"))
    assert [each.category for each in found] == ["A08"] * 6 + ["A07"]
    assert len({each.url for each in found}) == 7
    doubled = '<document-link url="https://example.org/r.pdf"><category code="A08"/></document-link>'
    other = '<document-link url="https://example.org/p.pdf"><category code="A02"/></document-link>'
    assert [each.url for each in iati.reports(iati.activity(project("x", more=doubled * 2 + other)))] == [
        "https://example.org/r.pdf"
    ]


def test_a_link_the_record_declares_a_picture_is_not_a_report() -> None:
    # IREX's record lists its logo among a project's results, and declares it a picture (29 November 2026). The
    # project's record keeps the link as IATI gives it; only the reports leave it out. A link that declares no
    # format, as four of Hivos's reports do, is still a report.
    picture = "https://aidstream.s3.us-west-2.amazonaws.com/documents/Es-logo-20180425010437.png"
    logo = (
        f'<document-link url="{picture}" '
        'format="image/png"><title><narrative xml:lang="en">Esma\'ni Logo</narrative></title>'
        '<category code="A08"/></document-link>'
    )
    undeclared = '<document-link url="https://example.org/r.pdf"><category code="A08"/></document-link>'
    record = iati.activity(project("x", more=logo + undeclared))
    assert [(each.url, each.format) for each in record.documents] == [
        (picture, "image/png"),
        ("https://example.org/r.pdf", None),
    ]
    assert [each.url for each in iati.reports(record)] == ["https://example.org/r.pdf"]


@pytest.mark.parametrize(
    ("narratives", "text"),
    [
        pytest.param(
            '<narrative xml:lang="fr">Une subvention</narrative><narrative xml:lang="en">A grant</narrative>',
            "A grant",
            id="English by its own language",
        ),
        pytest.param(
            '<narrative xml:lang="fr">Une subvention</narrative><narrative>A grant</narrative>',
            "A grant",
            id="English by the project's language",
        ),
        pytest.param(
            '<narrative xml:lang="fr">Une subvention</narrative><narrative xml:lang="es">Una</narrative>',
            "Une subvention",
            id="no English: the first",
        ),
    ],
)
def test_the_english_text_is_taken_else_the_first(narratives: str, text: str) -> None:
    record = project("x", more=f'<description type="1">{narratives}</description>')
    assert [each.text for each in iati.activity(record).descriptions] == [text]


@pytest.mark.parametrize(
    ("record", "refusal"),
    [
        pytest.param(project("x", title="None"), "no title", id="a title given as None"),
        pytest.param(project("x", status="9"), "its status the code '9'", id="a status it does not know"),
        pytest.param(
            project("x", more='<participating-org role="9"/>'), "a role the code '9'", id="a role it does not know"
        ),
        pytest.param(project("x", more="<participating-org/>"), "role", id="an organisation with no role"),
        pytest.param(
            project("x", more="<budget><value>5</value></budget>"), "a value with no currency", id="no currency"
        ),
        pytest.param(
            project("x", more='<budget><value currency="EUR"></value></budget>'),
            "which is not a number",
            id="an empty value",
        ),
        pytest.param(
            project("x", more='<recipient-country code="KE" percentage="a"/>'),
            "'a', which is not a number",
            id="a percentage that is not a number",
        ),
        pytest.param(
            project(
                "x",
                more='<transaction><transaction-type code="2"/><value currency="EUR">5</value></transaction>',
            ),
            "date",
            id="a commitment with no date",
        ),
        pytest.param(project("x", more="<recipient-country/>"), "a place with no code", id="a place with no code"),
        pytest.param(
            project("x", more='<sector vocabulary="1"/>'), "a sector with no code", id="a sector with no code"
        ),
        pytest.param(
            project("x", more='<document-link><category code="A01"/></document-link>'),
            "a document with no address",
            id="a document with no address",
        ),
        pytest.param(
            project("x", more='<document-link url="https://example.org/a.pdf"/>'),
            "a document with no category",
            id="a document with no category",
        ),
    ],
)
def test_a_record_this_reading_cannot_copy_fails_naming_why(record: str, refusal: str) -> None:
    with pytest.raises(ValueError, match=refusal):
        iati.activity(record)


def test_an_organisation_given_twice_is_one_with_both_roles() -> None:
    given = '<participating-org ref="XM-3" role="1"><narrative>Org</narrative></participating-org>'
    record = iati.activity(project("x", more=given + given.replace('"1"', '"4"')))
    assert [(each.name, each.reference, each.roles) for each in record.organisations] == [
        ("Org", "XM-3", ("funding", "implementing"))
    ]


@pytest.mark.parametrize(
    ("given", "asked"),
    [
        pytest.param(
            "https://drive.google.com/file/d/1MT8U8EetrHNlwdHKDVi8m68aqYOOq62N/view?usp=sharing",
            "https://drive.google.com/uc?export=download&id=1MT8U8EetrHNlwdHKDVi8m68aqYOOq62N",
            id="a Drive file",
        ),
        pytest.param(
            "https://docs.google.com/spreadsheets/d/1AbC/edit#gid=0",
            "https://docs.google.com/spreadsheets/d/1AbC/export?format=xlsx",
            id="a Sheet",
        ),
        pytest.param("https://hivos.org/assets/report.pdf", "https://hivos.org/assets/report.pdf", id="any other link"),
    ],
)
def test_a_linked_report_is_downloaded_from_its_download_address(given: str, asked: str) -> None:
    assert iati.download(given) == asked
