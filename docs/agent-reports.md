# Reports from TheraBee agents

The host assigns one turn number within a subject's session. Agents that finish at different times use the scope of the turn they assessed. This lets the host tell a late Notes report from a report about the current turn.

| Component | Status | Input and result | Acceptance example |
| --- | --- | --- | --- |
| Agent report | Available | The host binds a role and assessment to a `TurnScope`. | Notes can report that its assessment was unavailable on turn 2. |
| Combine reports | Available | Collect reports for one scope and return a stop recommendation with assessment coverage. | A Notes flag still recommends a stop when Screening reports clear. |
| Record the stop | Available | Apply the recommendation to subject lock storage and identify a new or carried lock. | A later turn from the same subject returns the original lock. |
| Host payload | Available | Project the lock result into a minimal payload with optional structured details. | The host can request the triggering role without receiving the session notes. |
| Offline example | Available | Feed scripted agent reports through the adapters and inspect the host output. | Notes alone flags one turn. The next turn carries the lock and a different subject stays clear. |

## Create a report

```python
from therabee_safety.agent_reports import AgentReport, AgentRole, AssessmentStatus, TurnScope

scope = TurnScope(subject_id="subject-7", session_id="visit-2", turn=2)
report = AgentReport(scope, AgentRole.NOTES, AssessmentStatus.UNAVAILABLE)
```

Use pseudonymous IDs supplied by the host. Each ID accepts up to 128 ASCII characters, starts with a letter or digit, and can also contain periods, underscores, colons and hyphens. Turn numbers start at 1. Keep conversation text in the host.

Use `CLEAR` when the agent completed its assessment and raised no concern. Use `FLAGGED` when the agent recommends a stop. An agent that could not complete its assessment can report `UNAVAILABLE`. If no report arrives, the host has no assessment from that role. Host software handles enforcement and routes any external notification after applying its own review policy.

## Combine a turn's reports

Pass the expected scope even when the host has received no reports. This example adds a Screening flag to the unavailable Notes report above.

```python
from therabee_safety.aggregation import TurnOutcome, combine_reports

screening = AgentReport(scope, AgentRole.SCREENING, AssessmentStatus.FLAGGED)
result = combine_reports(scope, [report, screening])
assert result.outcome is TurnOutcome.STOP
assert result.roles_with(AssessmentStatus.UNAVAILABLE) == {AgentRole.NOTES}
assert result.missing_roles == {AgentRole.THERAPIST, AgentRole.RECOMMENDER}
```

A flag from any role recommends a stop. A turn is clear only when every role reports clear and there are no conflicting assessments. Other turns are incomplete. Repeated copies of a report count once. If a role sends different assessments for the same turn, both remain in `result.reports`. A later clear report cannot cancel a flag. Reports from another scope raise `ValueError`.

## Record a stop

Pass the combined assessment to `apply_agent_lock`. Share the same store with `SafetyEngine` so either caller can see a lock from an earlier session.

```python
from therabee_safety import InMemoryLockStorage
from therabee_safety.agent_locks import apply_agent_lock

store = InMemoryLockStorage()
first = apply_agent_lock(result, store)
assert first.newly_recorded
repeat = apply_agent_lock(result, store)
assert repeat.record == first.record and not repeat.newly_recorded
```

The first insert wins for each subject. An agent-created record keeps the original turn and flagged roles with an empty message excerpt. A clear or incomplete turn reads the current lock. A result with `record=None` means the subject had no lock at that check.

The adapter needs a store with `get` and atomic `put_if_absent`. The latter returns the stored record and a boolean indicating whether this call inserted it. The in-memory store implements both operations within one process. Existing engine integrations can continue using the original storage protocol.

## Choose what the host receives

Pass the lock result to `host_stop_payload`. By default the payload contains one field, `lock_state`. Its value is `new` on the first insert and `carried` when a lock already exists. A value of `none` means the store had no lock at this check. Assessment coverage is available separately on the combined turn result.

```python
from therabee_safety.host_payload import host_stop_payload

assert host_stop_payload(first) == {"lock_state": "new"}
assert host_stop_payload(repeat, include_trigger_roles=True) == {
    "lock_state": "carried",
    "trigger_roles": ["screening"],
}
```

Set `include_trigger_turn=True` to include the original session ID and its one-based turn number. Either option reads the agent record that created the lock. Older engine locks have no structured agent origin, so both optional fields are omitted for those locks. The host handles any notification.

## Run the Notes example

After installing the package, run this command from the repository root.

```sh
python examples/notes_stop.py
```

The example prints one JSON record per turn. All four agents report clear on the opening turn. On turn 2, Notes alone flags the exchange. The host requests the triggering roles and original turn, so its payload identifies Notes and turn 2 of `visit-1`. The follow-up assessments are clear, but the host still sees the carried lock. Only turn 2 produces a new stop. A second subject uses the same store and has no lock.

This checks how the package handles scripted assessments. The example runs offline and prints structured fields. Live agent assessment remains future work. Clinical review and external notifications belong to the host.
