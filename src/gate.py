"""Fail the build if a new run is clearly worse than the baseline.

    python -m src.gate reports/new_run.json baselines/lfm.json

A mistake is a value that is wrong, missed or made up. The new run fails if either
    one field has more than FIELD_MARGIN mistakes above that field's worst baseline run, or
    all fields together have more than TOTAL_MARGIN mistakes above the worst baseline run.

Why a margin: the same model and prompt do not give the same mistakes every time. With
about 19 values in a field, one mistake moves its score by about 5 points, so a gate with
no margin would fail at random. The two margins are a first guess, to be checked against
how much the baseline runs really differ.
"""
import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

from src.fields import LOAN_FIELDS
from src.score import LABELS, print_summary, score

FIELD_MARGIN = 1
TOTAL_MARGIN = 2
MIN_BASELINE_RUNS = 3


def count_by_run(summary):
    """Return one {field: number of mistakes} for each run."""
    runs = [Counter() for _ in summary["runs"]]
    for mistake in summary["mistakes"]:
        runs[mistake["run"] - 1][mistake["field"]] += 1
    return runs


def find_regressions(new, baseline):
    """Return a sentence for each way the new run is clearly worse."""
    [now], before = count_by_run(new), count_by_run(baseline)
    worse = []
    for field in LOAN_FIELDS:
        allowed = max(run[field] for run in before) + FIELD_MARGIN
        if now[field] > allowed:
            worse.append(f"{field}: {now[field]} mistakes, and at most {allowed} are allowed")
    allowed = max(run.total() for run in before) + TOTAL_MARGIN
    if now.total() > allowed:
        worse.append(f"all fields: {now.total()} mistakes, and at most {allowed} are allowed")
    return worse


def check_comparable(new, baseline, labels_sha256):
    """Raise ValueError if comparing the two would not be fair."""
    if len(baseline["runs"]) < MIN_BASELINE_RUNS:
        raise ValueError(f"the baseline has {len(baseline['runs'])} run(s) and needs {MIN_BASELINE_RUNS}")
    if baseline["labels_sha256"] != labels_sha256:
        raise ValueError("the answer key has changed since the baseline was saved, so save it again")
    for key in ("model", "effort"):  # the prompt may differ: that is what is being tested
        if new[key] != baseline[key]:
            raise ValueError(f"the baseline has a different {key}: {baseline[key]}, not {new[key]}")
    if any(new["unanswered"]):
        raise ValueError(f"{len(new['unanswered'][0])} document(s) got no answer, so run it again")


def main():
    parser = argparse.ArgumentParser(description="Compare a run with the baseline.")
    parser.add_argument("report", type=Path)
    parser.add_argument("baseline", type=Path)
    args = parser.parse_args()

    labels_text = LABELS.read_text(encoding="utf-8")
    try:
        baseline = json.loads(args.baseline.read_text(encoding="utf-8"))
        new = score([json.loads(args.report.read_text(encoding="utf-8"))], json.loads(labels_text))
        check_comparable(new, baseline, hashlib.sha256(labels_text.encode("utf-8")).hexdigest()[:12])
    except FileNotFoundError as error:
        sys.exit(f"NOT CHECKED: {error.filename} does not exist.")
    except ValueError as problem:
        sys.exit(f"NOT CHECKED: {problem}.")

    print_summary(new)
    worse = find_regressions(new, baseline)
    if worse:
        print("\nFAILED: worse than the baseline.\n  " + "\n  ".join(worse))
        sys.exit(1)
    print("\nPASSED: not clearly worse than the baseline.")


if __name__ == "__main__":
    main()
