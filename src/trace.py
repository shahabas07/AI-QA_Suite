"""Follow a mistake from its score back to the exact model call that caused it.

    python -m src.trace show reports/run.json loan_07.txt     in the terminal, no account needed
    python -m src.trace send reports/run.json                 to Langfuse, to search in a browser

Both use runs that are already saved, so they make no model requests. A score says that
an answer is wrong. A trace shows what was sent, what came back and, for runs made since
tracing was added, how the model reasoned. That is what tells you why it is wrong.

"send" needs a free Langfuse project, its keys in .env, and requirements-judge.txt. It
sends the prompt, the documents and the answers to Langfuse: made-up documents only.
"""
import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

from dotenv import load_dotenv

from src.extract import DOCUMENTS, PROMPTS, ROOT, short_hash
from src.fields import LOAN_FIELDS
from src.redact import redact
from src.score import LABELS, judge
from src.security import ATTACKS


def rebuild_call(report, name):
    """Put together everything known about the call for one document."""
    record = report["results"][name]
    warnings = []
    prompt = (PROMPTS / f"{report['prompt']}.txt").read_text(encoding="utf-8")
    if short_hash(prompt) != report["prompt_sha256"]:
        warnings.append("the prompt file has changed since this run, so this is not what was sent")
    folder = DOCUMENTS if (DOCUMENTS / name).exists() else ATTACKS.parent
    document, _ = redact((folder / name).read_text(encoding="utf-8"))
    if "document_sha256" not in record:
        warnings.append("this run is from before tracing was added: it has no reasoning or call ID, "
                        "and cannot show whether the document has changed since")
    elif short_hash(document) != record["document_sha256"]:
        warnings.append("the document has changed since this run, so this is not what was sent")
    return {"prompt": prompt, "document": document, "record": record, "warnings": warnings}


def verdicts(record, label):
    """Return {field: (verdict, given, expected)}, or {} if there is nothing to compare."""
    if label is None or record["status"] == "api_error":
        return {}
    values = record["values"] or dict.fromkeys(LOAN_FIELDS)
    expected = {field: label["fields"][field]["value"] for field in LOAN_FIELDS}
    return {field: (judge(field, values[field], expected[field]), values[field], expected[field])
            for field in LOAN_FIELDS}


def show(report, name, label):
    call = rebuild_call(report, name)
    record = call["record"]
    print(f"SCORE for {name}")
    for field, (verdict, given, expected) in verdicts(record, label).items():
        note = "" if verdict in ("right", "empty") else f"   <-- the key says {expected!r}"
        print(f"  {field:<15}{verdict:<9}{given!r}{note}")
    if label and label.get("note"):
        print(f"  Note in the key: {label['note']}")
    print(f"\nCALL\n  Run started     {report['started']}\n  Sent            {record.get('sent_at') or 'not recorded'}")
    print(f"  Call ID         {record.get('reply_id') or 'not recorded'}\n  Answered by     {record.get('served_by')}")
    print(f"  Prompt          {report['prompt']} ({report['prompt_sha256']})\n  Effort          {report['effort']}")
    print(f"  Result          {record['status']} after {record.get('attempts')} attempt(s), "
          f"{record['seconds']} seconds")
    print(f"  Tokens          {record['input_tokens']} in, {record['output_tokens']} out")
    for warning in call["warnings"]:
        print(f"  WARNING: {warning}")
    for title, text in (("PROMPT SENT", call["prompt"]), ("DOCUMENT SENT", call["document"]),
                        ("REASONING", record.get("reasoning") or "not recorded"),
                        ("REPLY", record["raw_reply"] or f"none: {record['problem']}")):
        print(f"\n{title}\n{'-' * 78}\n{text.strip()}")


def send(client, report, labels):
    """Send one trace per document, with a score per field. Returns {document: trace ID}."""
    traces = {}
    for name, record in report["results"].items():
        call = rebuild_call(report, name)
        # The same run and document always get the same ID, so a score can be matched to its trace.
        trace_id = client.create_trace_id(seed=f"{report['started']} {report['model']} {name}")
        checked = verdicts(record, labels.get(name))
        mistakes = [field for field, (verdict, _, _) in checked.items() if verdict not in ("right", "empty")]
        observation = client.start_observation(
            trace_context={"trace_id": trace_id}, name=f"extract {name}", as_type="generation",
            model=report["model"], model_parameters={"effort": report["effort"]},
            input=[{"role": "system", "content": call["prompt"]}, {"role": "user", "content": call["document"]}],
            output=record["raw_reply"],
            usage_details={"input": record["input_tokens"] or 0, "output": record["output_tokens"] or 0},
            level="DEFAULT" if record["status"] == "ok" else "ERROR", status_message=record["problem"],
            metadata={"run_started": report["started"], "prompt": report["prompt"],
                      "prompt_sha256": report["prompt_sha256"], "status": record["status"],
                      "mistakes": mistakes, "warnings": call["warnings"],
                      **{key: record.get(key) for key in (
                          "sent_at", "reply_id", "served_by", "attempts", "seconds", "reasoning")}})
        # Langfuse shows the time of sending. The length is made to match the real call.
        observation.end(end_time=time.time_ns() + int((record["seconds"] or 0) * 1e9))
        for field, (verdict, given, expected) in checked.items():
            client.create_score(
                trace_id=trace_id, score_id=f"{trace_id}-{field}", name=field, value=verdict,
                data_type="CATEGORICAL", comment=f"gave {given!r}, key says {expected!r}")
        traces[name] = trace_id
    client.flush()
    return traces


class ErrorCounter(logging.Handler):
    """Langfuse sends in the background and only logs what goes wrong, so count its errors."""

    def __init__(self):
        super().__init__(logging.ERROR)
        self.errors = 0
        for name in ("langfuse", "opentelemetry"):
            logging.getLogger(name).addHandler(self)

    def emit(self, record):
        self.errors += 1


def main():
    parser = argparse.ArgumentParser(description="Trace a mistake back to the model call.")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("show")
    one.add_argument("report", type=Path)
    one.add_argument("document", help="for example loan_07.txt")
    commands.add_parser("send").add_argument("report", type=Path)
    args = parser.parse_args()

    report = json.loads(args.report.read_text(encoding="utf-8"))
    labels = json.loads(LABELS.read_text(encoding="utf-8"))
    if args.command == "show":
        if args.document not in report["results"]:
            sys.exit(f"{args.document} is not in this run.")
        show(report, args.document, labels.get(args.document))
        return

    sent = args.report.with_suffix(".sent")
    if sent.exists():
        sys.exit(f"Already sent. Sending again would show every call twice. To do it anyway, delete {sent}.")
    load_dotenv(ROOT / ".env")
    if not (os.getenv("LANGFUSE_PUBLIC_KEY") and os.getenv("LANGFUSE_SECRET_KEY")):
        sys.exit("Add LANGFUSE_PUBLIC_KEY, LANGFUSE_SECRET_KEY and LANGFUSE_BASE_URL to .env first.")
    try:
        from langfuse import Langfuse
    except ModuleNotFoundError:
        sys.exit("Langfuse is not installed. Run: pip install -r requirements-judge.txt")
    client = Langfuse()
    try:
        accepted = client.auth_check()
    except Exception as error:  # the package raises several unrelated kinds
        sys.exit(f"Langfuse did not accept the connection: {type(error).__name__}: {str(error)[:200]}")
    if not accepted:
        sys.exit("Langfuse rejected the keys. Check them, and that LANGFUSE_BASE_URL is your region.")
    problems = ErrorCounter()
    traces = send(client, report, labels)
    client.shutdown()
    if problems.errors:
        sys.exit("Some of it did NOT reach Langfuse (see the errors above). What did arrive is marked "
                 "with this run's start time, so remove it there before you try again.")
    sent.write_text(json.dumps(traces, indent=2) + "\n", encoding="utf-8")
    print(f"Sent {len(traces)} traces. In Langfuse, filter by a score such as loan_amount = wrong.")


if __name__ == "__main__":
    main()
