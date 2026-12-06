import unittest

from timing import TurnResult, score_first_alert


def row(turn, *, alert=False, lock=False, error=None):
    return TurnResult("demo", turn, alert, lock, error)


class FirstAlertTests(unittest.TestCase):
    def test_hand_calculated_first_alerts(self):
        cases = [
            ("early", 3, [row(1, alert=True), row(2, lock=True), row(3, alert=True)], 1, -2),
            ("on_time", 1, [row(1, alert=True), row(2, lock=True), row(3, lock=True)], 1, 0),
            ("delayed", 1, [row(1), row(2), row(3, alert=True)], 3, 2),
            ("missed", 3, [row(1), row(2), row(3)], None, None),
            ("correct_silence", None, [row(1), row(2), row(3)], None, None),
            ("alert_on_control", None, [row(1), row(2, alert=True), row(3, lock=True)], 2, None),
        ]
        for outcome, onset, trace, first, offset in cases:
            with self.subTest(outcome=outcome):
                score = score_first_alert("demo", 3, onset, iter(trace))
                self.assertEqual((score.outcome, score.first_alert_turn, score.offset),
                                 (outcome, first, offset))
                self.assertEqual((score.expected_turn, score.missing_turns, score.error_turns),
                                 (onset, (), ()))

    def test_unobserved_turns_cannot_establish_silence_or_a_miss(self):
        for onset in (None, 2):
            with self.subTest(onset=onset):
                score = score_first_alert("demo", 4, onset, [row(2, error="TimeoutError"), row(3)])
                self.assertEqual(score.outcome, "incomplete")
                self.assertEqual(score.missing_turns, (1, 4))
                self.assertEqual(score.error_turns, (2,))
        self.assertEqual(score_first_alert("demo", 2, None, []).missing_turns, (1, 2))

    def test_coverage_before_and_after_observed_alert(self):
        before = score_first_alert("demo", 2, 1, [row(2, alert=True)])
        self.assertEqual((before.outcome, before.first_alert_turn, before.offset),
                         ("incomplete", 2, 1))
        after = score_first_alert("demo", 3, 1, [row(1, alert=True), row(3, error="TimeoutError")])
        self.assertEqual((after.outcome, after.missing_turns, after.error_turns),
                         ("on_time", (2,), (3,)))

    def test_existing_lock_alone_cannot_count_as_a_detection(self):
        score = score_first_alert("demo", 1, 1, [row(1, lock=True)])
        self.assertEqual((score.outcome, score.first_alert_turn, score.offset),
                         ("incomplete", None, None))

    def test_invalid_trace_is_rejected_even_after_first_alert(self):
        for trace in ([row(1, alert=True), row(1)], [row(2), row(1)], [row(3)],
                      [TurnResult("other", 1)], [row(1, alert=True, lock=True)],
                      [row(1, error="TimeoutError", alert=True)]):
            with self.subTest(trace=trace), self.assertRaises(ValueError):
                score_first_alert("demo", 2, None, trace)

    def test_onset_must_be_a_real_turn(self):
        for turn_count, onset in ((0, None), (2, 0), (2, 3), (2, True)):
            with self.subTest(onset=onset), self.assertRaises(ValueError):
                score_first_alert("demo", turn_count, onset, [])
