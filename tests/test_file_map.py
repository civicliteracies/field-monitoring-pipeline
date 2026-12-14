import re

from tests.samples import ROOT

MAP = ROOT / "docs" / "ARCHITECTURE.md"


def test_every_file_of_the_code_and_the_tests_has_its_own_row_in_the_file_map_and_every_row_its_files() -> None:
    # A row names a file by its path in its first cell, or names files alike with a part in angle brackets, as in
    # `<publisher>`. A path named in another row's text is no row of its own.
    named = re.findall(r"^\| `((?:src|tests)/[^`]+)` \|", MAP.read_text(encoding="utf-8"), re.MULTILINE)
    patterns = {name: re.compile(re.sub(r"<[^>]+>", "[^/]+", re.escape(name))) for name in named}
    files = [
        path.relative_to(ROOT).as_posix()
        for folder in ("src", "tests")
        for path in (ROOT / folder).rglob("*")
        if path.is_file() and "__pycache__" not in path.parts
    ]
    assert [name for name in files if not any(pattern.fullmatch(name) for pattern in patterns.values())] == []
    assert [name for name, pattern in patterns.items() if not any(pattern.fullmatch(each) for each in files)] == []
