"""Score saved extraction runs against the answer key, field by field.

    python -m src.score reports/extract_A.json reports/extract_B.json
    python -m src.score reports/extract_*.json --save baselines/name.json

Give it several runs of the same model and prompt to see how much scores vary.
It makes no requests, so it is free and can be repeated.

Each value falls into one group:
    right      matches the key
    wrong      the document gives a value, and the model gave a different one
    missed     the document gives a value, and the model gave none
    made_up    the document gives no value, but the model gave one
    empty      neither gives a value, which is correct

Precision = right / (right + wrong + made_up): how far to trust a value it gives.
Recall    = right / (right + wrong + missed):  how much of what is there it finds.
So a made-up value lowers precision but not recall.

A malformed or refused reply gives no usable values, so they count as missed.
A document with an api_error was never answered, so it is left out and reported.
"""
import argparse
import hashlib
import json
import math
import sys
from collections import Counter
from pathlib import Path

from src.fields import LOAN_FIELDS

ROOT = Path(__file__).resolve().parent.parent
LABELS = ROOT / "labels" / "labels.json"
SAME_IN_EVERY_RUN = ("model", "effort", "prompt", "prompt_sha256")


def matches(field, given, expected):
    """Is this the same value? Ignores capitals, spacing and a full stop at the end."""
    if isinstance(given, str) and isinstance(expected, str):
        if field == "interest_rate":  # a formula: "X plus 2%" is the same as "X + 2%"
            given, expected = (t.replace(" plus ", "+").replace(" ", "") for t in (given, expected))
        given, expected = (" ".join(t.lower().split()).rstrip(".") for t in (given, expected))
        return given == expected
    if isinstance(given, str) or isinstance(expected, str):
        return False
    return math.isclose(given, expected, abs_tol=1e-6)


def judge(field, given, expected):
    if expected is None:
        return "empty" if given is None else "made_up"
    if given is None:
        return "missed"
    return "right" if matches(field, given, expected) else "wrong"


def ratio(part, whole):
    return round(part / whole, 4) if whole else None  # None: nothing to measure


def rates(counts):
    right, wrong = counts["right"], counts["wrong"]
    return {"precision": ratio(right, right + wrong + counts["made_up"]),
            "recall": ratio(right, right + wrong + counts["missed"])}


def score_run(results, labels):
    """Return ({field: counts}, [mistakes], [documents with no answer])."""
    counts = {field: Counter() for field in LOAN_FIELDS}
    mistakes, unanswered = [], []
    for name, label in labels.items():
        record = results[name]
        if record["status"] == "api_error":
            unanswered.append(name)
            continue
        values = record["values"] or dict.fromkeys(LOAN_FIELDS)
        for field in LOAN_FIELDS:
            given, expected = values[field], label["fields"][field]["value"]
            verdict = judge(field, given, expected)
            counts[field][verdict] += 1
            if verdict not in ("right", "empty"):
                mistakes.append({"document": name, "field": field, "kind": verdict,
                                 "given": given, "expected": expected, "status": record["status"]})
    return counts, mistakes, unanswered


def score(reports, labels):
    """Combine runs into one summary. Raises ValueError if they cannot be compared."""
    waiting = [name for name, label in labels.items() if label["reviewed"] is not True]
    if waiting:
        raise ValueError(f"{len(waiting)} labels are not reviewed yet, so a score would mean nothing")
    for report in reports:
        if set(report["results"]) != set(labels):
            raise ValueError(f"the run started {report['started']} covers "
                             f"{len(report['results'])} documents, not all {len(labels)}")
    for key in SAME_IN_EVERY_RUN:
        if len({report[key] for report in reports}) > 1:
            raise ValueError(f"the runs have a different {key}, so they cannot be combined")

    runs = [score_run(report["results"], labels) for report in reports]
    fields = {}
    for field in LOAN_FIELDS:
        total = sum((counts[field] for counts, _, _ in runs), Counter())
        fields[field] = {**rates(total),
                         "per_run": [rates(counts[field]) for counts, _, _ in runs],
                         **{kind: total[kind] for kind in ("right", "wrong", "missed", "made_up", "empty")}}
    return {
        **{key: reports[0][key] for key in SAME_IN_EVERY_RUN},
        "runs": [report["started"] for report in reports],
        "documents": len(labels),
        "statuses": dict(Counter(r["status"] for report in reports for r in report["results"].values())),
        "unanswered": [names for _, _, names in runs],
        "fields": fields,
        "mistakes": [{"run": number, **mistake}
                     for number, (_, mistakes, _) in enumerate(runs, 1) for mistake in mistakes],
    }


def show(value):
    return "  n/a" if value is None else f"{value:5.0%}"


def spread(per_run, name):
    values = [run[name] for run in per_run if run[name] is not None]
    return f"{min(values):.0%} to {max(values):.0%}" if len(values) > 1 else ""


def print_summary(summary):
    print(f"{summary['model']}, prompt {summary['prompt']}, {len(summary['runs'])} run(s) "
          f"of {summary['documents']} documents")
    print("Replies: " + ", ".join(f"{n} {status}" for status, n in summary["statuses"].items()) + "\n")
    print(f"{'field':<15}precision  recall  right  wrong  missed  made up  range over runs (P / R)")
    for field, row in summary["fields"].items():
        ranges = " / ".join(filter(None, (spread(row["per_run"], n) for n in ("precision", "recall"))))
        print(f"{field:<15}{show(row['precision']):>9}  {show(row['recall']):>6}  {row['right']:5}  "
              f"{row['wrong']:5}  {row['missed']:6}  {row['made_up']:7}  {ranges}")
    if summary["mistakes"]:
        print("\nMistakes")
    for m in summary["mistakes"]:
        reason = "" if m["status"] == "ok" else f" ({m['status']} reply)"
        print(f"  run {m['run']}  {m['document']}  {m['field']:<13}  {m['kind']:<7}  "
              f"gave {m['given']!r}, key says {m['expected']!r}{reason}")
    left_out = sum(map(len, summary["unanswered"]))
    if left_out:
        print(f"\nLeft out: {left_out} document(s) that got no answer. Run the extraction again.")


def main():
    parser = argparse.ArgumentParser(description="Score extraction runs against the answer key.")
    parser.add_argument("reports", nargs="+", type=Path)
    parser.add_argument("--save", type=Path, help="also save the scores to this file")
    args = parser.parse_args()

    labels_text = LABELS.read_text(encoding="utf-8")
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in args.reports]
    try:
        summary = score(reports, json.loads(labels_text))
    except ValueError as problem:
        sys.exit(f"Cannot score: {problem}.")
    print_summary(summary)
    if args.save:
        if any(summary["unanswered"]):
            sys.exit("Not saved: some documents got no answer.")
        # Shows later whether the answer key has changed since this score.
        summary["labels_sha256"] = hashlib.sha256(labels_text.encode("utf-8")).hexdigest()[:12]
        args.save.parent.mkdir(exist_ok=True)
        args.save.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"\nSaved to {args.save}")


if __name__ == "__main__":
    main()
