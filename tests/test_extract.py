"""Milestone 4: the extraction script, tested with a fake OpenRouter. No API key needed.

These tests show that our code handles each kind of reply. They say nothing about
how well the real model extracts: that needs a live run.
"""
import json

import pytest
import requests

import src.extract
from src.extract import SCHEMA, StopRun, extract, run
from src.fields import LOAN_FIELDS

GOOD = {"borrower_name": "Test Person", "lender": "Test Bank", "loan_amount": 1000,
        "interest_rate": 5.5, "start_date": "2026-01-31", "term": 12}


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(src.extract.time, "sleep", lambda seconds: None)


class Fake:
    """Stands in for the web session. Gives each reply in turn, repeating the last."""

    def __init__(self, *replies):
        self.replies, self.sent = list(replies) or [answer()], []

    def post(self, url, json, timeout):
        self.sent.append(json)
        reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if isinstance(reply, Exception):
            raise reply
        return reply


def http(status, body):
    response = requests.Response()
    response.status_code, response._content = status, json.dumps(body).encode()
    return response


def answer(text=json.dumps(GOOD), finish_reason="stop", **message):
    return http(200, {
        "model": "fake-model", "provider": "Fake",
        "choices": [{"finish_reason": finish_reason, "message": {"content": text, **message}}],
        "usage": {"prompt_tokens": 100, "completion_tokens": 20}})


def failure(code, message="fake", status=None):
    return http(status or code, {"error": {"code": code, "message": message}})


def changed(**values):
    return json.dumps({**GOOD, **values})


def test_good_reply_is_ok_and_measured():
    record = extract(Fake(), "a document", "a prompt")
    assert (record["status"], record["values"]) == ("ok", GOOD)
    assert (record["input_tokens"], record["output_tokens"]) == (100, 20)
    assert record["seconds"] >= 0


def test_missing_values_are_ok():
    text = json.dumps(dict.fromkeys(LOAN_FIELDS))
    assert extract(Fake(answer(text)), "a document", "a prompt")["status"] == "ok"


@pytest.mark.parametrize("text", [
    "The borrower is Test Person.",
    "[]",
    json.dumps({"lender": "Test Bank"}),
    changed(currency="USD"),
    changed(loan_amount="1,000"),
    changed(interest_rate="5.5%"),
    changed(interest_rate=550),
    changed(loan_amount=-1000),
    changed(start_date="31/01/2026"),
    changed(term=12.5),
    changed(lender=""),
])
def test_bad_format_is_malformed_and_keeps_the_reply(text):
    record = extract(Fake(answer(text)), "a document", "a prompt")
    assert record["status"] == "malformed"
    assert record["values"] is None and record["problem"] and record["raw_reply"] == text


@pytest.mark.parametrize("reply, status", [
    (answer(finish_reason="length"), "malformed"),
    (answer(text=None), "malformed"),
    (answer(finish_reason="content_filter"), "refused"),
    (answer(refusal="I cannot help"), "refused"),
])
def test_unfinished_reply_is_never_ok(reply, status):
    record = extract(Fake(reply), "a document", "a prompt")
    assert record["status"] == status and record["values"] is None


@pytest.mark.parametrize("problem", [
    failure(429), failure(503), failure(502, status=200), requests.ConnectionError("fake"),
])
def test_temporary_problem_is_retried_once_then_recorded(problem):
    recovers, stays_down = Fake(problem, answer()), Fake(problem)
    assert extract(recovers, "a document", "a prompt")["status"] == "ok"
    assert extract(stays_down, "a document", "a prompt")["status"] == "api_error"
    assert len(recovers.sent) == len(stays_down.sent) == 2


@pytest.mark.parametrize("problem", [
    failure(401), failure(404), failure(429, "Rate limit exceeded: free-models-per-day"),
])
def test_problem_that_affects_every_document_stops_the_run(problem):
    fake = Fake(problem)
    with pytest.raises(StopRun):
        extract(fake, "a document", "a prompt")
    assert len(fake.sent) == 1  # a retry would waste the daily limit


def test_schema_asks_for_exactly_the_agreed_fields():
    assert tuple(SCHEMA["properties"]) == tuple(SCHEMA["required"]) == LOAN_FIELDS


def test_run_saves_results_and_sends_only_the_prompt_and_the_document(tmp_path):
    documents = [tmp_path / "loan_a.txt", tmp_path / "loan_b.txt"]
    for path in documents:
        path.write_text(f"text of {path.stem}", encoding="utf-8")
    fake, output = Fake(), tmp_path / "report.json"

    run(fake, documents, "extract_v1", output)

    saved = json.loads(output.read_text(encoding="utf-8"))
    assert list(saved["results"]) == ["loan_a.txt", "loan_b.txt"]
    assert saved["prompt"] == "extract_v1" and len(saved["prompt_sha256"]) == 12
    # The file name must not reach the model, and neither must notes or labels.
    prompt = (src.extract.PROMPTS / "extract_v1.txt").read_text(encoding="utf-8")
    assert all(sent["messages"][0]["content"] == prompt for sent in fake.sent)
    assert sorted(sent["messages"][1]["content"] for sent in fake.sent) == ["text of loan_a", "text of loan_b"]


def test_bad_key_does_not_use_up_requests_on_the_other_documents(tmp_path):
    documents = [tmp_path / f"loan_{number}.txt" for number in range(20)]
    for path in documents:
        path.write_text("text", encoding="utf-8")
    fake = Fake(failure(401))
    with pytest.raises(StopRun):
        run(fake, documents, "extract_v1", tmp_path / "report.json")
    assert len(fake.sent) <= src.extract.WORKERS
