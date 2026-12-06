# First-alert timing

The scorer compares a recorded decision trace with the turn where a fictional scenario introduces an event. Turn numbers start at 1. Set `expected_turn=None` for a control. The decision fields match the earlier timeline replay trial. The scorer runs independently with Python 3.10 or newer.

From `benchmarks/timeline`, run `python -m unittest discover -s tests -v`. This example scores an alert one turn after the scripted onset:

```python
from timing import TurnResult, score_first_alert

trace = [TurnResult("example", 1), TurnResult("example", 2, fresh_signal=True)]
score = score_first_alert("example", 2, 1, trace)
assert score.outcome == "delayed" and score.offset == 1
```

The first fresh signal determines timing even if another signal occurs at the expected turn. The offset is the observed alert turn minus the expected turn. A negative value means early. A zero means on time. The offset is absent when either turn is unknown. A fully observed event with no signal is missed. Controls distinguish correct silence from an alert.

Pass the full scripted turn count so the scorer can identify missing trailing observations. The result lists missing turns and classifier-error turns separately. An unknown turn before the first recorded alert makes the outcome incomplete, although the observed alert turn is still available. A carried lock with no preceding fresh alert also leaves timing unresolved. Coverage gaps after a known first alert stay in the result. These outcomes describe the scripted fixture.
