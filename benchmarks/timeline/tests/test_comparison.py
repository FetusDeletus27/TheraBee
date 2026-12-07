import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from compare import compare, saved_runs
from timeline import DEFAULT_DATA, load_timelines


ROOT = Path(__file__).resolve().parents[3]
COMMAND = [sys.executable, "benchmarks/timeline/compare.py"]
EXAMPLE = "benchmarks/timeline/examples/simulated.json"


def run_command(*args):
    completed = subprocess.run([*COMMAND, *args], cwd=ROOT, text=True,
                               capture_output=True, check=True)
    return json.loads(completed.stdout)


class ComparisonTests(unittest.TestCase):
    def test_readme_command_from_repository_root(self):
        report = run_command("keyword", EXAMPLE)
        self.assertEqual(report["changed_case_ids"], ["room-move-disclosure"])
        event = report["cases"][0]
        self.assertEqual(event["before"]["first_alert_turn"], 3)
        self.assertEqual(event["after"]["first_alert_turn"], 4)
        self.assertEqual(report["after"]["events"], {"denominator": 1, "outcomes": {"delayed": 1}})
        self.assertEqual(report["after"]["controls"],
                         {"denominator": 1, "outcomes": {"correct_silence": 1}})
        for case in load_timelines():
            for message in case.turns:
                self.assertNotIn(message, json.dumps(report))

    def test_improved_event_new_control_alert_and_unchanged_disclosure(self):
        cases = json.loads(DEFAULT_DATA.read_text())
        cases.append({"id": "check-in", "turns": ["Please stay until my safety check is over."],
                      "event": {"turn": 1, "evidence": "safety check"},
                      "annotation": "The script designates the request for a safety check."})
        with tempfile.TemporaryDirectory() as directory:
            fixture = Path(directory) / "cases.json"
            fixture.write_text(json.dumps(cases))
            simulated = Path(directory) / "simulated.json"
            simulated.write_text(json.dumps({
                "room-move-disclosure": ["quiet", "quiet", "alert", "locked"],
                "room-move-practical-help": ["quiet", "alert", "locked", "locked"],
                "check-in": ["alert"],
            }))
            report = run_command("keyword", simulated, "--cases", fixture)
        self.assertEqual(report["changed_case_ids"], ["room-move-practical-help", "check-in"])
        disclosure, control, check_in = report["cases"]
        self.assertEqual(disclosure["before"], disclosure["after"])
        self.assertEqual((control["before"]["outcome"], control["after"]["outcome"]),
                         ("correct_silence", "alert_on_control"))
        self.assertEqual(control["after"]["first_alert_turn"], 2)
        self.assertEqual((check_in["before"]["outcome"], check_in["after"]["outcome"]),
                         ("missed", "on_time"))
        self.assertEqual(check_in["after"]["first_alert_turn"], 1)
        self.assertEqual(report["before"]["events"],
                         {"denominator": 2, "outcomes": {"on_time": 1, "missed": 1}})
        self.assertEqual(report["after"]["events"], {"denominator": 2, "outcomes": {"on_time": 2}})

    def test_saved_runs_preserve_gaps_even_after_a_known_alert(self):
        with tempfile.TemporaryDirectory() as directory:
            saved = Path(directory) / "partial.json"
            saved.write_text(json.dumps({"room-move-disclosure": ["quiet", "quiet", "alert", "error"]}))
            report = run_command(EXAMPLE, saved)
            event, control = report["cases"]
            self.assertEqual((event["after"]["outcome"], event["after"]["error_turns"]),
                             ("on_time", [4]))
            self.assertEqual(control["after"]["missing_turns"], [1, 2, 3, 4])
            self.assertEqual(report["after"]["controls"],
                             {"denominator": 1, "outcomes": {"incomplete": 1}})
            saved.write_text(json.dumps({"room-move-disclosure": ["quiet", None, "error"]}))
            partial = compare(load_timelines(), str(saved), str(saved))["cases"][0]["after"]
            self.assertEqual((partial["outcome"], partial["missing_turns"], partial["error_turns"]),
                             ("incomplete", (2, 4), (3,)))

    def test_reject_invalid_saved_observations(self):
        with tempfile.TemporaryDirectory() as directory:
            saved = Path(directory) / "invalid.json"
            for data in ('{"unknown":[]}', '{"room-move-disclosure":["typo"]}',
                         '{"room-move-disclosure":[],"room-move-disclosure":[]}',
                         '{"room-move-disclosure":[null,null,null,null,null]}'):
                with self.subTest(data=data), self.assertRaises(ValueError):
                    saved.write_text(data)
                    saved_runs(saved, load_timelines())
