"""Connects Promptfoo to our saved runs, answer key and scoring rules."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from src.fields import LOAN_FIELDS  # noqa: E402
from src.score import LABELS, judge  # noqa: E402

REPORTS = ROOT / "reports"


def read_labels():
    return json.loads(LABELS.read_text(encoding="utf-8"))


def newest_run(model, prompt):
    """Return the results of the latest complete run of this setup, or None."""
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in REPORTS.glob("*.json")]
    wanted = [r for r in reports if (r["model"], r["prompt"]) == (model, prompt)
              and set(r["results"]) == set(read_labels())]
    return max(wanted, key=lambda r: r["started"])["results"] if wanted else None


def make_tests(config=None):
    """One Promptfoo test for each document."""
    return [{"description": name, "vars": {"document": name}} for name in read_labels()]


def call_api(prompt, options, context):
    """Promptfoo calls this for an answer. The prompt here is just the document's name."""
    setup = options["config"]
    results = newest_run(setup["model"], setup["prompt"])
    if results is None:
        return {"error": f"No complete saved run of {setup['model']} with {setup['prompt']}"}
    record = results[prompt]
    if record["status"] != "ok":
        return {"error": f"{record['status']}: {record['problem']}"}
    return {"output": json.dumps(record["values"], ensure_ascii=False)}


def check_answer(output, context):
    """Promptfoo calls this to mark an answer, field by field."""
    values = json.loads(output) if isinstance(output, str) else output
    fields = read_labels()[context["vars"]["document"]]["fields"]
    parts = []
    for field in LOAN_FIELDS:
        given, expected = values[field], fields[field]["value"]
        verdict = judge(field, given, expected)
        good = verdict in ("right", "empty")
        reason = f"{field}: {verdict}" if good else f"{field}: {verdict}, gave {given!r}, key says {expected!r}"
        parts.append({"pass": good, "score": float(good), "reason": reason, "named_scores": {field: float(good)}})
    problems = [part["reason"] for part in parts if not part["pass"]]
    return {
        "pass": not problems,
        "score": sum(part["score"] for part in parts) / len(parts),
        "reason": "; ".join(problems) or "all six fields are right",
        "named_scores": {field: part["score"] for field, part in zip(LOAN_FIELDS, parts)},
    }
