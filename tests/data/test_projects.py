import re
from pathlib import Path

from field_monitoring_pipeline.data import reading
from field_monitoring_pipeline.data.projects import ALONE, HELD, QUOTED, prepare_held
from field_monitoring_pipeline.data.reading import Usable


def test_the_held_projects_instructions_write_only_flags_the_code_offers_and_their_example_builds() -> None:
    text = (Path(reading.__file__).parent / "instructions" / f"{HELD}.md").read_text(encoding="utf-8")
    assert f"`{reading.BEGIN}`" in text
    assert f"`{reading.END}`" in text
    # Every flag the instructions write out is one the code offers, and each fact's own "not stated" flag is written.
    written = set(re.findall(r"`(?:fieldbook )?--([a-z-]+)`", text))
    assert ALONE <= written <= QUOTED | ALONE | {"none"}
    [example] = [line for line in text.splitlines() if line.startswith("fieldbook ")]
    assert isinstance(prepare_held("Any text.", ()).use(example), Usable)
