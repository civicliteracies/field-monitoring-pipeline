"""A record, written as the block on top of a card or as a file of its own, and read back.

A card's record is written between two `---` lines, one field per line, each value in JSON, and a field that holds
parts with its parts indented under it; it is read back by the card's kind alone, into that kind's record.
"""

import json
from typing import Literal, cast, overload

from pydantic import BaseModel, TypeAdapter

from field_monitoring_pipeline.data.models import Call, Event, Kind, Project, Report, Strategy

# The line above and below a card's record.
FENCE = "---"


def record_block(record: BaseModel) -> list[str]:
    lines = [FENCE]
    for name, value in record.model_dump(mode="json").items():
        if isinstance(value, dict):
            lines.append(f"{name}:")
            lines += [f"  {part}: {json.dumps(inner)}" for part, inner in cast("dict[str, object]", value).items()]
        else:
            lines.append(f"{name}: {json.dumps(value)}")
    return [*lines, FENCE]


def record_text(record: BaseModel) -> str:
    # A file that holds a record and nothing below it: what a strategy stores, and the top of every card.
    return "\n".join(record_block(record)) + "\n"


def _fields(text: str) -> dict[str, object]:
    lines = text.split("\n")
    fields: dict[str, object] = {}
    parts: dict[str, object] = {}
    for line in lines[1 : lines.index(FENCE, 1)]:
        name, _, value = line.strip().partition(":")
        if line.startswith("  "):
            parts[name] = json.loads(value)
        elif value:
            fields[name] = json.loads(value)
        else:
            fields[name] = parts = {}
    return fields


# One reader per kind, each declared with its record type.
_CALL: TypeAdapter[Call] = TypeAdapter(Call)
_REPORT: TypeAdapter[Report] = TypeAdapter(Report)
_STRATEGY: TypeAdapter[Strategy] = TypeAdapter(Strategy)
_PROJECT: TypeAdapter[Project] = TypeAdapter(Project)
_EVENT: TypeAdapter[Event] = TypeAdapter(Event)


@overload
def read_card(kind: Literal["calls"], text: str) -> Call: ...
@overload
def read_card(kind: Literal["reports"], text: str) -> Report: ...
@overload
def read_card(kind: Literal["strategies"], text: str) -> Strategy: ...
@overload
def read_card(kind: Literal["projects"], text: str) -> Project: ...
@overload
def read_card(kind: Literal["events"], text: str) -> Event: ...
def read_card(kind: Kind, text: str) -> Call | Report | Strategy | Project | Event:
    fields = _fields(text)
    match kind:
        case "calls":
            return _CALL.validate_python(fields)
        case "reports":
            return _REPORT.validate_python(fields)
        case "strategies":
            return _STRATEGY.validate_python(fields)
        case "projects":
            return _PROJECT.validate_python(fields)
        case "events":
            return _EVENT.validate_python(fields)
