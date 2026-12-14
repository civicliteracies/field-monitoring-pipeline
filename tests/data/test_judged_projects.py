"""The topic check over 1,034 funded projects from IATI, in five sets, each judged by hand as in CLI's field,
borderline, not, or not judged.

Each project is read as the run reads it: its copy updated last in IATI's files of 29 November 2026, kept with
only the parts the topic check reads (its identifier, its title, its descriptions, its status and its sectors),
read through the run's own reader, with its sector codes named from the copy of IATI's sector list kept beside the
topic list, frozen as of 29 November as that list is. Each carries the check's own answers on it, kept so a change
to the rule shows: its topics, its grade when it is kept, and the reason when it is set aside. On the fifth set,
judged before any score was run, the rule keeps 110, of which 106 are in the field or borderline (96.4%); 95 of its
96 `sure` are, and 11 of its 14 `likely`. A phrase and its form with a hyphen count as one phrase for the grade.
One test asks the check for the same answer on every project; another counts these figures from the check's own
answers.
"""

import json
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from field_monitoring_pipeline.data import iati
from field_monitoring_pipeline.data.models import Topic
from field_monitoring_pipeline.data.projects import subject
from field_monitoring_pipeline.data.tags import Kept, SetAside, check, grade, read_sectors
from tests.samples import judged_list

JUDGED = Path(__file__).parent / "judged"
LISTED = judged_list(JUDGED / "projects-topic-list.toml")
NAMES = read_sectors(JUDGED / "iati-sectors.json")
PROJECTS: list[dict[str, Any]] = json.loads((JUDGED / "projects.json").read_text(encoding="utf-8"))


def _check(project: dict[str, Any]) -> Kept | SetAside:
    return check(LISTED, subject(iati.activity(project["record"]), LISTED, NAMES), ())


def test_the_judged_projects_are_all_there() -> None:
    assert Counter(project["set"] for project in PROJECTS) == {
        "testset": 286,
        "holdout": 180,
        "set3": 210,
        "set4": 208,
        "set5": 150,
    }


@pytest.mark.parametrize("project", PROJECTS, ids=[f"{each['set']} {each['number']}" for each in PROJECTS])
def test_each_judged_project_gets_the_measured_answer(project: dict[str, Any]) -> None:
    # The topics as kept, in their order, each once: the list's order is the check's own.
    expected = (
        Kept(topics=tuple(Topic(name=name, mark=LISTED.topics[name].mark) for name in project["topics"]))
        if project["topics"]
        else SetAside(reason=project["reason"])
    )
    assert _check(project) == expected
    if project["topics"]:
        record = iati.activity(project["record"])
        texts = tuple(each.text for each in record.descriptions)
        assert grade(LISTED, record.title, texts) == project["grade"]


def test_the_measured_figures_on_the_fifth_set_are_the_check_s_own() -> None:
    # Y is in CLI's field, B borderline, N not, U not judged.
    fifth = [project for project in PROJECTS if project["set"] == "set5"]
    kept = [project for project in fifth if isinstance(_check(project), Kept)]
    right = Counter(project["judged"] in {"Y", "B"} for project in kept)
    assert (right[True], len(kept)) == (106, 110)
    assert round(100 * right[True] / len(kept), 1) == 96.4
    records = [(iati.activity(project["record"]), project["judged"] in {"Y", "B"}) for project in kept]
    graded = Counter(
        (grade(LISTED, record.title, tuple(each.text for each in record.descriptions)), right)
        for record, right in records
    )
    assert (graded["sure", True], graded["sure", True] + graded["sure", False]) == (95, 96)
    assert (graded["likely", True], graded["likely", True] + graded["likely", False]) == (11, 14)
