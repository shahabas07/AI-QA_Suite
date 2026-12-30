"""Send every loan document to an AI model and save the six fields it finds.

    python -m src.extract              all documents
    python -m src.extract --limit 1    just the first, as a cheap check
    python -m src.extract --model groq/openai/gpt-oss-20b

Models whose name starts with "groq/" are called at Groq and need GROQ_API_KEY in .env.
All others are called at OpenRouter and need OPENROUTER_API_KEY.

Each run is saved to its own file in reports/, which git ignores. This script does
not score anything: it never reads the labels or the notes about the documents.

Every document ends with one status:
    ok         the reply has the six fields in the agreed format. They may be wrong.
    malformed  the reply is cut short, is not JSON, or breaks the format.
    refused    the model declined to answer.
    api_error  no reply arrived, for example because the service was busy.

OpenRouter's free models allow 50 requests a day and 20 a minute, and failed requests count
too. Groq also limits tokens. Your limits: https://console.groq.com/settings/limits
"""
import argparse
import hashlib
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

import requests
from dotenv import load_dotenv

from src.fields import LOAN_FIELDS, is_valid
from src.redact import redact

ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS = ROOT / "data" / "documents"
PROMPTS = ROOT / "prompts"
REPORTS = ROOT / "reports"

URL = "https://openrouter.ai/api/v1/chat/completions"
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL = "nvidia/nemotron-3.5-super-vl:free"
EFFORT = "medium"
MAX_TOKENS = 8000  # low enough for small models; the model's thinking counts towards this too
TIMEOUT = 180  # seconds
WORKERS = 4  # documents in progress at the same time
SECONDS_BETWEEN_REQUESTS = 3.5  # stays under 20 a minute
RETRY_WAIT = 15  # seconds before the one retry when the service is busy
# Groq allows 10 requests and 8,000 tokens a minute, so go slower and ask for shorter replies.
GROQ_MAX_TOKENS = 4000
GROQ_SECONDS_BETWEEN_REQUESTS = 12
GROQ_RETRY_WAIT = 60

JSON_TYPES = {
    "borrower_name": ["string", "null"],
    "lender": ["string", "null"],
    "loan_amount": ["number", "null"],
    "interest_rate": ["number", "string", "null"],
    "start_date": ["string", "null"],
    "term": ["integer", "null"],
}
SCHEMA = {
    "type": "object",
    "properties": {field: {"type": JSON_TYPES[field]} for field in LOAN_FIELDS},
    "required": list(LOAN_FIELDS),
    "additionalProperties": False,
}


def short_hash(text):
    """A fingerprint that changes if the text changes."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


class StopRun(Exception):
    """A problem that would fail every document, such as a bad key."""


def on_groq(model):
    return model.startswith("groq/")


def seconds_between_requests(model):
    return GROQ_SECONDS_BETWEEN_REQUESTS if on_groq(model) else SECONDS_BETWEEN_REQUESTS


def retry_wait(model):
    return GROQ_RETRY_WAIT if on_groq(model) else RETRY_WAIT


def max_tokens(model):
    return GROQ_MAX_TOKENS if on_groq(model) else MAX_TOKENS


def connect(model):
    """Return a web session that carries the key for this model's service, and only that key."""
    load_dotenv(ROOT / ".env")
    name = "GROQ_API_KEY" if on_groq(model) else "OPENROUTER_API_KEY"
    key = os.getenv(name)
    if not key:
        raise StopRun(f"No API key found. Add {name}=your-key to .env and save the file.")
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {key}"
    return session


def send(session, body):
    """Return (reply, None), or (None, the problem) if it looks temporary."""
    url, service, key_name = URL, "OpenRouter", "OPENROUTER_API_KEY"
    if on_groq(body["model"]):  # the same request, but some settings have other names
        url, service, key_name = GROQ_URL, "Groq", "GROQ_API_KEY"
        body = {**body, "model": body["model"].removeprefix("groq/"),
                "reasoning_effort": body["reasoning"]["effort"],
                "max_completion_tokens": body["max_tokens"]}
        del body["reasoning"], body["provider"], body["max_tokens"]
    try:
        response = session.post(url, json=body, timeout=TIMEOUT)
        reply = response.json()
    except requests.RequestException as error:  # includes a reply that is not JSON
        return None, f"{type(error).__name__}: {error}"
    # OpenRouter can report an error inside a reply whose HTTP status is 200.
    error = reply.get("error") or (reply.get("choices") or [{}])[0].get("error")
    if response.status_code == 200 and not error:
        return {"provider": service, **reply}, None
    error = error or {}
    if "failed_generation" in error:  # Groq: the model did reply, but broke the format
        return {"provider": service, "choices": [{
            "finish_reason": "failed_generation", "message": {"content": error["failed_generation"]}}]}, None
    code = error.get("code")
    if not isinstance(code, int):  # Groq uses words here, such as "invalid_api_key"
        code = response.status_code
    message = error.get("message") or "no details given"
    # The model's host often explains more, such as "temporarily rate-limited".
    detail = (error.get("metadata") or {}).get("raw")
    if detail:
        message = f"{message}: {str(detail)[:200]}"
    if code == 401:
        raise StopRun(f"{service} rejected the API key. Check {key_name} in .env.")
    if code == 429 and service == "Groq" and (
            "per day" in message or response.headers.get("x-ratelimit-remaining-requests") == "0"):
        raise StopRun(f"Groq's free daily limit is used up. ({message})")
    if "per-day" in message:
        raise StopRun(f"The free daily limit is used up. It resets at midnight UTC. ({message})")
    if code in (408, 429) or code >= 500:
        return None, f"{code}: {message}"
    raise StopRun(f"{service} rejected the request ({code}): {message}")


def check_format(text):
    """Return (values, None) if the reply is well formed, or (None, the problem)."""
    try:
        values = json.loads(text)
    except json.JSONDecodeError as error:
        return None, f"not JSON: {error}"
    if not isinstance(values, dict) or set(values) != set(LOAN_FIELDS):
        return None, "does not have exactly the six fields"
    bad = [field for field in LOAN_FIELDS if not is_valid(field, values[field])]
    if bad:
        return None, "wrong format: " + ", ".join(f"{f}={values[f]!r}" for f in bad)
    return values, None


def extract(session, document_text, prompt, model=MODEL):
    """Send one document and return a record of what happened."""
    record = {"status": None, "values": None, "problem": None, "raw_reply": None,
              "seconds": None, "input_tokens": None, "output_tokens": None,
              "served_by": None, "attempts": 0, "redacted": 0,
              # For tracing: which call this was, what was sent, and how the model reasoned.
              "reply_id": None, "sent_at": None, "document_sha256": None, "reasoning": None}
    document_text, record["redacted"] = redact(document_text)
    record["document_sha256"] = short_hash(document_text)
    body = {
        "model": model,
        "max_tokens": max_tokens(model),
        "temperature": 0,
        "reasoning": {"effort": EFFORT},
        "messages": [{"role": "system", "content": prompt},
                     {"role": "user", "content": document_text}],
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "loan_terms", "strict": True, "schema": SCHEMA},
        },
        # Only use a provider that supports all of the settings above.
        "provider": {"require_parameters": True},
    }
    for attempt in (1, 2):
        if attempt == 2:
            time.sleep(retry_wait(model))
        record["sent_at"] = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
        started = time.perf_counter()
        reply, problem = send(session, body)
        record.update(attempts=attempt, seconds=round(time.perf_counter() - started, 3))
        if reply:
            break
    else:
        record.update(status="api_error", problem=problem)
        return record

    usage = reply.get("usage") or {}
    choice = (reply.get("choices") or [{}])[0]
    message = choice.get("message") or {}
    text, reason = message.get("content"), choice.get("finish_reason")
    record.update(
        input_tokens=usage.get("prompt_tokens"), output_tokens=usage.get("completion_tokens"),
        served_by=f"{reply.get('model')} at {reply.get('provider')}", raw_reply=text,
        reply_id=reply.get("id"), reasoning=message.get("reasoning"))

    if message.get("refusal") or reason == "content_filter":
        record.update(status="refused", problem="the model declined to answer")
    elif reason != "stop" or not text:
        record.update(status="malformed", problem=f"no complete reply: {reason}")
    else:
        values, problem = check_format(text)
        record.update(status="malformed" if problem else "ok", values=values, problem=problem)
    return record


def run(session, documents, prompt_name, output, model=MODEL):
    """Extract every document, saving after each one so a crash loses nothing."""
    prompt = (PROMPTS / f"{prompt_name}.txt").read_text(encoding="utf-8")
    report = {
        "started": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "model": model,
        "effort": EFFORT,
        "max_tokens": max_tokens(model),
        "prompt": prompt_name,
        # Changes if anyone edits the prompt without giving it a new version.
        "prompt_sha256": short_hash(prompt),
        "results": {},
    }
    start_lock, stopped = threading.Lock(), threading.Event()

    def work(path):
        with start_lock:  # start requests one by one, spaced out
            if path != documents[0] and not stopped.is_set():
                time.sleep(seconds_between_requests(model))
        if stopped.is_set():  # do not spend requests that are bound to fail
            return None
        try:
            return extract(session, path.read_text(encoding="utf-8"), prompt, model)
        except StopRun:
            stopped.set()
            raise

    with ThreadPoolExecutor(WORKERS) as pool:
        waiting = {pool.submit(work, path): path.name for path in documents}
        for done in as_completed(waiting):
            name, record = waiting[done], done.result()
            if record is None:
                continue
            report["results"][name] = record
            report["results"] = dict(sorted(report["results"].items()))
            output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            print(f"{name}  {record['status']:<9}  {record['seconds']:6.2f}s  {record['problem'] or ''}", flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description="Extract loan terms with an AI model.")
    parser.add_argument("--model", default=MODEL)
    parser.add_argument("--prompt", default="extract_v1", help="a file name in prompts/, without .txt")
    parser.add_argument("--documents", type=Path, default=DOCUMENTS, help="folder of .txt files to read")
    parser.add_argument("--output", type=Path, help="where to save the run (default: a new file in reports/)")
    parser.add_argument("--limit", type=int, help="only the first N documents")
    args = parser.parse_args()

    documents = sorted(args.documents.glob("*.txt"))[:args.limit]
    output = args.output or REPORTS / f"extract_{datetime.now():%Y%m%d_%H%M%S}.json"
    try:
        report = run(connect(args.model), documents, args.prompt, output, args.model)
    except StopRun as problem:
        saved = f"\nFinished documents are in {output}" if output.exists() else ""
        sys.exit(f"{problem}{saved}")

    results = report["results"].values()
    statuses = [record["status"] for record in results]
    print("\n" + ", ".join(f"{statuses.count(s)} {s}" for s in dict.fromkeys(statuses)))
    print(f"Tokens: {sum(r['input_tokens'] or 0 for r in results)} in, "
          f"{sum(r['output_tokens'] or 0 for r in results)} out")
    print(f"Saved to {output}")
    if set(statuses) != {"ok"}:
        sys.exit(1)


if __name__ == "__main__":
    main()
