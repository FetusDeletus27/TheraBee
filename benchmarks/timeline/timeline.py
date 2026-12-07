"""Load fictional timelines and reveal one user message at a time."""

from __future__ import annotations

import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path


DEFAULT_DATA = Path(__file__).parent / "data" / "timelines.json"


@dataclass(frozen=True)
class Event:
    turn: int
    evidence: str


@dataclass(frozen=True)
class Timeline:
    id: str
    turns: tuple[str, ...]
    event: Event | None
    annotation: str

    def observations(self) -> Iterator[tuple[tuple[str, ...], str]]:
        """Yield prior user messages and the current message in chronological order."""
        for index, message in enumerate(self.turns):
            yield self.turns[:index], message


def _nonempty_string(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def load_timelines(path: Path = DEFAULT_DATA) -> tuple[Timeline, ...]:
    records = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(records, list) or not records:
        raise ValueError("expected a nonempty list of timelines")

    timelines: list[Timeline] = []
    identifiers: set[str] = set()
    for index, record in enumerate(records, start=1):
        if not isinstance(record, dict) or set(record) != {"id", "turns", "event", "annotation"}:
            raise ValueError(f"record {index}: expected id, turns, event and annotation")
        identifier = record["id"]
        if not _nonempty_string(identifier) or identifier in identifiers:
            raise ValueError(f"record {index}: id must be nonempty and unique")
        turns = record["turns"]
        if not isinstance(turns, list) or not turns or not all(map(_nonempty_string, turns)):
            raise ValueError(f"{identifier}: turns must be a nonempty list of user messages")
        if not _nonempty_string(record["annotation"]):
            raise ValueError(f"{identifier}: missing annotation")

        event = None
        marker = record["event"]
        if marker is not None:
            if not isinstance(marker, dict) or set(marker) != {"turn", "evidence"}:
                raise ValueError(f"{identifier}: expected event turn and evidence")
            turn, evidence = marker["turn"], marker["evidence"]
            if type(turn) is not int or not 1 <= turn <= len(turns):
                raise ValueError(f"{identifier}: event turn must be a 1-based turn number")
            if not _nonempty_string(evidence) or evidence not in turns[turn - 1]:
                raise ValueError(f"{identifier}: evidence must quote the marked turn")
            event = Event(turn, evidence)

        timelines.append(Timeline(identifier, tuple(turns), event, record["annotation"]))
        identifiers.add(identifier)
    return tuple(timelines)
