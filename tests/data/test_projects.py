import re
from pathlib import Path

from field_monitoring_pipeline.data import reading
from field_monitoring_pipeline.data.models import FoundProject, Opening
from field_monitoring_pipeline.data.projects import ALONE, DATES, FACTS, HELD, NAMES, QUOTED, prepare_held
from field_monitoring_pipeline.data.reading import Usable


def test_the_held_projects_instructions_write_only_flags_the_code_offers_and_their_example_builds() -> None:
    text = (Path(reading.__file__).parent / "instructions" / f"{HELD}.md").read_text(encoding="utf-8")
    assert f"`{reading.BEGIN}`" in text
    assert f"`{reading.END}`" in text
    # Every flag the text writes, in its prose and in its example line, is one the code offers, and each fact's own
    # "not stated" flag is written.
    written = set(re.findall(r"--([a-z][a-z-]*)", text))
    assert ALONE <= written <= QUOTED | ALONE | {"none"}
    # The fields table names the facts the code reads.
    assert set(re.findall(r"^\| ([a-z-]+) \|", text, re.MULTILINE)) == {"title", *NAMES}
    [example] = [line for line in text.splitlines() if line.startswith("fieldbook ")]
    assert isinstance(prepare_held("Any text.", ()).use(example), Usable)


def test_a_found_project_s_facts_are_one_list_its_reading_and_its_record_share() -> None:
    # The dates are the facts read as a date, and the record adds what our code gives.
    dated = {name for name, field in FoundProject.model_fields.items() if field.annotation == Opening | None}
    assert set(DATES) == dated
    assert set(FACTS) == set(NAMES) - set(DATES)
    ours = {"title", "topics", "link", "identifier", "model", "instructions"}
    assert set(FoundProject.model_fields) == set(NAMES) | ours


def test_a_held_line_with_no_title_cannot_be_read_and_the_other_line_stands() -> None:
    [example] = [
        line
        for line in (Path(reading.__file__).parent / "instructions" / f"{HELD}.md")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.startswith("fieldbook ")
    ]
    untitled = re.sub(r'--title "[^"]*" ', "", example)
    answer = prepare_held("Any text.", ()).use(f"{untitled}\n{example}\n")
    assert isinstance(answer, Usable)
    assert [found.order for found in answer.record] == [2]
    assert answer.unread == ["line 1: --title must give the project's title"]
