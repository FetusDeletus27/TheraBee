import json
import subprocess
import sys
from pathlib import Path

from examples.notes_stop import replay
from therabee_safety import InMemoryLockStorage


ROOT = Path(__file__).resolve().parents[1]


def test_notes_example_command_from_repository_root():
    run = subprocess.run([sys.executable, "examples/notes_stop.py"], cwd=ROOT,
                         capture_output=True, text=True, check=True)
    origin = {"trigger_roles": ["notes"], "trigger_turn": {"session_id": "visit-1", "turn": 2}}
    rows = [json.loads(line) for line in run.stdout.splitlines()]
    assert rows == [
        {"subject": "subject-a", "turn": 1, "assessment": "clear", "host": {"lock_state": "none"}},
        {"subject": "subject-a", "turn": 2, "assessment": "stop", "host": {"lock_state": "new", **origin}},
        {"subject": "subject-a", "turn": 3, "assessment": "clear", "host": {"lock_state": "carried", **origin}},
        {"subject": "subject-b", "turn": 1, "assessment": "clear", "host": {"lock_state": "none"}},
    ]
    assert run.stderr == ""


def test_notes_example_preserves_original_record_in_shared_store():
    store = InMemoryLockStorage()
    turns = replay(store)
    next(turns)
    assert store.get("subject-a") is None
    next(turns)
    original = store.get("subject-a")
    assert original is not None and original.message_excerpt == ""
    for row in turns:
        assert row["host"]["lock_state"] != "new"
        assert store.get("subject-a") is original
    assert store.get("subject-b") is None
