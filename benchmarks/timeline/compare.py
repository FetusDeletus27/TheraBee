"""Compare first-alert scores for two runs on the same fictional timelines."""

import argparse
import json
from collections import Counter
from dataclasses import asdict
from pathlib import Path

from timeline import DEFAULT_DATA, load_timelines
from timing import TurnResult, score_first_alert


def unique_cases(pairs):
    cases = {}
    for key, value in pairs:
        if key in cases:
            raise ValueError(f"duplicate case ID: {key}")
        cases[key] = value
    return cases


def saved_runs(path, cases):
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique_cases)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object keyed by case ID")
    if data.keys() - {case.id for case in cases}:
        raise ValueError("prediction file contains an unknown case ID")

    traces = {}
    for case in cases:
        observations = data.get(case.id, [])
        if not isinstance(observations, list) or len(observations) > len(case.turns):
            raise ValueError(f"{case.id}: expected at most one observation per scripted turn")
        rows = []
        for turn, status in enumerate(observations, start=1):
            if status is None:
                continue
            if status not in ("quiet", "alert", "locked", "error"):
                raise ValueError(f"{case.id} turn {turn}: unknown observation")
            rows.append(TurnResult(case.id, turn, fresh_signal=status == "alert",
                                   already_locked=status == "locked",
                                   classifier_error="recorded error" if status == "error" else None))
        traces[case.id] = rows
    return traces


def evaluate(source, cases):
    if source == "keyword":
        from replay import replay
        traces = {case.id: replay(case) for case in cases}
    else:
        traces = saved_runs(Path(source), cases)

    scores = {}
    counts = {"events": Counter(), "controls": Counter()}
    for case in cases:
        expected = case.event.turn if case.event else None
        score = score_first_alert(case.id, len(case.turns), expected, traces[case.id])
        scores[case.id] = score
        counts["events" if case.event else "controls"][score.outcome] += 1

    summary = {group: {"denominator": sum(totals.values()), "outcomes": dict(totals)}
               for group, totals in counts.items()}
    return scores, summary


def compare(cases, before, after):
    previous, previous_summary = evaluate(before, cases)
    current, current_summary = evaluate(after, cases)
    return {
        "before": {"source": before, **previous_summary},
        "after": {"source": after, **current_summary},
        "changed_case_ids": [key for key in previous if previous[key] != current[key]],
        "cases": [{"before": asdict(previous[key]), "after": asdict(current[key])}
                  for key in previous],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", help="keyword or a saved prediction file")
    parser.add_argument("after", help="keyword or a saved prediction file")
    parser.add_argument("--cases", type=Path, default=DEFAULT_DATA, help="timeline fixture file")
    args = parser.parse_args()
    try:
        report = compare(load_timelines(args.cases), args.before, args.after)
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
