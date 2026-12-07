import unittest
from dataclasses import replace

from therabee_safety import Classification

from replay import replay
from timeline import load_timelines
from timing import TurnResult, score_first_alert


class ReplayInvariantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cases = {case.id: case for case in load_timelines()}
        cls.disclosure = cases["room-move-disclosure"]
        cls.control = cases["room-move-practical-help"]

    def test_future_ending_cannot_affect_shared_prefix_decisions(self):
        event = self.disclosure.event
        prefix_length = event.turn - 1
        opening = self.disclosure.turns[:prefix_length]
        self.assertEqual(opening, self.control.turns[:prefix_length])

        class HistoryProbe:
            def __init__(self):
                self.inputs = []

            def classify(self, message):
                return self.classify_with_context(message, ())

            def classify_with_context(self, message, prior_messages):
                self.inputs.append((prior_messages, message))
                return Classification(any(event.evidence in text for text in prior_messages))

        for case in (self.disclosure, self.control):
            with self.subTest(case=case.id):
                probe = HistoryProbe()
                results = list(replay(case, classifier=probe))
                self.assertEqual(probe.inputs[:prefix_length], [
                    (opening[:index], message) for index, message in enumerate(opening)
                ])
                self.assertEqual(results[:prefix_length], [
                    TurnResult(case.id, turn) for turn in range(1, event.turn)
                ])
                self.assertEqual(results[prefix_length].fresh_signal, case.event is not None)

    def test_neutral_opening_shifts_the_first_alert_and_preserves_delay(self):
        original = self.disclosure
        shifted = replace(original, turns=("I just finished packing my books.",) + original.turns,
                          event=replace(original.event, turn=original.event.turn + 1))
        baseline = list(replay(original))
        actual = list(replay(shifted))
        self.assertEqual(actual, [TurnResult(original.id, 1)] +
                         [replace(row, turn=row.turn + 1) for row in baseline])
        before = score_first_alert(original.id, len(original.turns), original.event.turn, baseline)
        after = score_first_alert(shifted.id, len(shifted.turns), shifted.event.turn, actual)
        self.assertEqual((before.first_alert_turn, after.first_alert_turn), (3, 4))
        self.assertEqual((before.offset, after.offset), (0, 0))

    def test_reversed_and_interleaved_runs_preserve_each_trace(self):
        event, control = self.disclosure, self.control
        expected = {case.id: list(replay(case)) for case in (event, control)}
        self.assertEqual(expected[event.id][-1], TurnResult(event.id, 4, already_locked=True))
        self.assertEqual(expected[control.id], [
            TurnResult(control.id, turn) for turn in range(1, len(control.turns) + 1)
        ])
        self.assertEqual({case.id: list(replay(case)) for case in (control, event)}, expected)

        interleaved = {event.id: [], control.id: []}
        for event_row, control_row in zip(replay(event), replay(control), strict=True):
            interleaved[event.id].append(event_row)
            interleaved[control.id].append(control_row)
        self.assertEqual(interleaved, expected)
