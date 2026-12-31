"""Compare two models, or two prompts, using runs that are already saved.

    python -m src.compare reports/*.json

Give it runs of exactly two setups (a setup is a model with a prompt). Runs that do not
cover every document are ignored. It makes no requests, so it is free.

A difference is called clear only if every run of one setup made fewer mistakes than
every run of the other, with at least MIN_RUNS runs of each. Otherwise it could just be
the variation you get from running the same setup twice. This is a simple rule for a few
runs, not a statistical test, and it speaks only about these documents.
"""
import argparse
import json
import sys
from pathlib import Path

from src.fields import LOAN_FIELDS
from src.gate import count_by_run
from src.score import LABELS, score

MIN_RUNS = 3


def group_runs(reports, labels):
    """Return {(model, prompt, prompt_sha256): [complete runs]}."""
    groups = {}
    for report in reports:
        answered = {n for n, r in report["results"].items() if r["status"] != "api_error"}
        if answered == set(labels):
            key = (report["model"], report["prompt"], report["prompt_sha256"])
            groups.setdefault(key, []).append(report)
    return groups


def verdict(a, b):
    """Compare two lists of mistakes per run. Return "A", "B", or why neither has won."""
    if max(a) < min(b):
        winner = "A"
    elif max(b) < min(a):
        winner = "B"
    else:
        return "same" if set(a) == set(b) and len(set(a)) == 1 else "overlap"
    return winner if min(len(a), len(b)) >= MIN_RUNS else "too few runs"


def compare(runs_a, runs_b, labels):
    """Return a row (name, mistakes per run for A, for B, verdict) per field and in total."""
    a, b = (count_by_run(score(runs, labels)) for runs in (runs_a, runs_b))
    rows = [(field, [run[field] for run in a], [run[field] for run in b]) for field in LOAN_FIELDS]
    rows.append(("all fields", [run.total() for run in a], [run.total() for run in b]))
    return [(*row, verdict(row[1], row[2])) for row in rows]


def main():
    parser = argparse.ArgumentParser(description="Compare two setups using saved runs.")
    parser.add_argument("reports", nargs="+", type=Path)
    args = parser.parse_args()

    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    groups = group_runs([json.loads(path.read_text(encoding="utf-8")) for path in args.reports], labels)
    if len(groups) != 2:
        found = "".join(f"\n  {model}, {prompt} ({sha})" for model, prompt, sha in groups)
        sys.exit(f"Need complete runs of exactly two setups, but found {len(groups)}:{found}")

    (name_a, runs_a), (name_b, runs_b) = groups.items()
    try:
        rows = compare(runs_a, runs_b, labels)
    except ValueError as problem:
        sys.exit(f"Cannot compare: {problem}.")
    for letter, (model, prompt, _), runs in (("A", name_a, runs_a), ("B", name_b, runs_b)):
        print(f"{letter}: {model}, prompt {prompt}, {len(runs)} run(s)")
    print(f"\nMistakes in each run, out of {len(labels)} documents\n{'':<15}{'A':<14}{'B':<14}result")
    meaning = {"A": "A is better", "B": "B is better", "same": "no difference seen",
               "overlap": "not clear: the runs overlap",
               "too few runs": f"not clear yet: needs {MIN_RUNS} runs of each"}
    for name, a, b, result in rows:
        print(f"{name:<15}{' '.join(map(str, a)):<14}{' '.join(map(str, b)):<14}{meaning[result]}")


if __name__ == "__main__":
    main()
