"""Milestone 11: a mistake can be followed back to its call. No API key or account needed."""
import copy
import json
from types import SimpleNamespace

import pytest

from src.extract import DOCUMENTS, PROMPTS, extract, short_hash
from src.score import LABELS
from src.trace import rebuild_call, send, show
from tests.test_extract import Fake, answer, http

KEY = json.loads(LABELS.read_text(encoding="utf-8"))
NAME = "loan_07.txt"
PROMPT = (PROMPTS / "extract_v1.txt").read_text(encoding="utf-8")


@pytest.fixture
def report():
    """A run of document 7, in which the model gave the wrong loan amount."""
    values = {field: label["value"] for field, label in KEY[NAME]["fields"].items()}
    reply = answer(json.dumps({**values, "loan_amount": 54000}), reasoning="The figure says 54,000.")
    body = {**reply.json(), "id": "gen-123"}
    record = extract(Fake(http(200, body)), (DOCUMENTS / NAME).read_text(encoding="utf-8"), PROMPT)
    return {"started": "2026-01-01T00:00:00+00:00", "model": "m", "effort": "e", "prompt": "extract_v1",
            "prompt_sha256": short_hash(PROMPT), "results": {NAME: record}}


class FakeLangfuse:
    def __init__(self):
        self.calls, self.scores, self.flushed = [], [], False

    def create_trace_id(self, seed):
        return f"trace of {seed}"

    def start_observation(self, **details):
        self.calls.append(details)
        return SimpleNamespace(end=lambda end_time: None)

    def create_score(self, **details):
        self.scores.append(details)

    def flush(self):
        self.flushed = True


def test_show_leads_from_the_mistake_to_the_call(report, capsys):
    show(report, NAME, KEY[NAME])
    shown = capsys.readouterr().out
    for part in ("the key says 45000", "gen-123", "The figure says 54,000.", "the words prevail", PROMPT.strip()):
        assert part in shown
    assert "WARNING" not in shown


def test_a_changed_prompt_or_document_is_pointed_out(report):
    changed = copy.deepcopy(report)
    changed["prompt_sha256"] = "other"
    changed["results"][NAME]["document_sha256"] = "other"
    assert len(rebuild_call(changed, NAME)["warnings"]) == 2


def test_a_run_from_before_tracing_can_still_be_shown(report, capsys):
    for key in ("reply_id", "sent_at", "document_sha256", "reasoning"):
        del report["results"][NAME][key]
    show(report, NAME, KEY[NAME])
    assert "before tracing was added" in capsys.readouterr().out


def test_send_links_each_score_to_its_call(report):
    client = FakeLangfuse()
    traces = send(client, report, KEY)
    [call] = client.calls
    assert call["trace_context"]["trace_id"] == traces[NAME]
    assert call["input"][0]["content"] == PROMPT and call["metadata"]["reply_id"] == "gen-123"
    assert call["metadata"]["mistakes"] == ["loan_amount"]
    assert len(client.scores) == 6 and {score["trace_id"] for score in client.scores} == {traces[NAME]}
    assert {score["name"]: score["value"] for score in client.scores}["loan_amount"] == "wrong"
    assert client.flushed


def test_an_unanswered_document_is_sent_without_scores(report):
    report["results"][NAME].update(status="api_error", values=None, raw_reply=None, problem="busy")
    client = FakeLangfuse()
    send(client, report, KEY)
    assert client.calls[0]["level"] == "ERROR" and client.scores == []
