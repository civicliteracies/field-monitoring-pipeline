import contextlib
import os
import sys
from collections.abc import Generator
from pathlib import Path
from typing import get_args

import pytest

from field_monitoring_pipeline.data.models import Kind
from field_monitoring_pipeline.data.store import LOG
from tests.samples import TOPIC_LIST, WATCH_LIST, Reads


# Each test of the morning run that asks for them gets the same watch list and topic list, written into its test folder.
@pytest.fixture
def watch_list(tmp_path: Path) -> Path:
    path = tmp_path / "config" / "sources.toml"
    path.parent.mkdir()
    path.write_text(WATCH_LIST, encoding="utf-8")
    return path


@pytest.fixture
def topic_list(watch_list: Path) -> Path:
    path = watch_list.parent / "tags.toml"
    path.write_text(TOPIC_LIST, encoding="utf-8")
    return path


# What a run reads, seen through Python's audit events whatever the form of the read: each open of the log for
# reading, and each listing of a kind's card folder or a folder inside it. An audit hook stays for the whole process,
# so it counts only while `_watched` holds a data folder.
_watched: list[Path] = []
_counts = {"log": 0, "listings": 0}


def _count(event: str, args: tuple[object, ...]) -> None:
    if not _watched or not isinstance(args[0], str | Path):
        return
    data, path = _watched[0], Path(args[0]).resolve()
    # An open is a read unless it opens the file for writing alone.
    if event == "open" and isinstance(flags := args[2], int) and flags & (os.O_WRONLY | os.O_RDWR) != os.O_WRONLY:
        _counts["log"] += path == data / LOG
    elif event in {"os.scandir", "os.listdir"}:
        _counts["listings"] += any(data / kind in (path, *path.parents) for kind in get_args(Kind.__value__))


sys.addaudithook(_count)


@contextlib.contextmanager
def _reads(data: Path) -> Generator[dict[str, int]]:
    _counts.update(log=0, listings=0)
    _watched[:] = [data.resolve()]
    try:
        yield _counts
    finally:
        _watched.clear()


@pytest.fixture
def reads() -> Reads:
    # The counts of one data folder's reads, from zero, while its block runs; the counting stops when the block
    # ends, however it ends.
    return _reads
