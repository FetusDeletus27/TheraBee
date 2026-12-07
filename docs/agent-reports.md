# Reports from TheraBee agents

The host assigns one turn number within a subject's session. Agents that finish at different times use the scope of the turn they assessed. This lets the host tell a late Notes report from a report about the current turn.

| Component | Status | Input and result | Acceptance example |
| --- | --- | --- | --- |
| Agent report | Available | The host binds a role and assessment to a `TurnScope`. | Notes can report that its assessment was unavailable on turn 2. |
| Combine reports | Planned | Collect reports for one scope and return a stop recommendation with assessment coverage. | A Notes flag still recommends a stop when Screening reports clear. |
| Record the stop | Planned | Apply the recommendation to subject lock storage and identify a new or carried lock. | A later turn from the same subject returns the original lock. |
| Host payload | Planned | Project the lock result into a minimal payload with optional structured details. | The host can request the triggering role without receiving the session notes. |
| Offline example | Planned | Feed scripted agent reports through the adapters and inspect the host output. | Notes alone flags one turn. The next turn carries the lock and a different subject stays clear. |

## Create a report

```python
from therabee_safety.agent_reports import AgentReport, AgentRole, AssessmentStatus, TurnScope

scope = TurnScope(subject_id="subject-7", session_id="visit-2", turn=2)
report = AgentReport(scope, AgentRole.NOTES, AssessmentStatus.UNAVAILABLE)
```

Use pseudonymous IDs supplied by the host. Each ID accepts up to 128 ASCII characters, starts with a letter or digit, and can also contain periods, underscores, colons and hyphens. Turn numbers start at 1. Keep conversation text in the host.

Use `CLEAR` when the agent completed its assessment and raised no concern. Use `FLAGGED` when the agent recommends a stop. An agent that could not complete its assessment can report `UNAVAILABLE`. If no report arrives, the host has no assessment from that role. Host software handles enforcement and routes any external notification after applying its own review policy.
