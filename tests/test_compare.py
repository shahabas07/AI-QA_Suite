"""Milestone 8: a winner is named only when the evidence is clear. No API key needed."""
import importlib.util
import json

import pytest

from src.compare import compare, group_runs, verdict
from src.extract import ROOT
from src.fields import LOAN_FIELDS

KEY = {"borrower_name": "Ann Lee", "lender": "Test Bank", "loan_amount": 1000,
       "interest_rate": 5.5, "start_date": "2026-01-31", "term": 12}
LABELS = {"d0": {"reviewed": True, "fields": {field: {"value": value} for field, value in KEY.items()}}}


def report(model="a", status="ok", **changes):
    values = {**KEY, **changes} if status == "ok" else None
    return {"started": "now", "model": model, "effort": "e", "prompt": "p", "prompt_sha256": "s",
            "results": {"d0": {"status": status, "problem": None, "values": values}}}


@pytest.mark.parametrize("a, b, result", [
    ([1, 2, 1], [3, 4, 3], "A"),
    ([5, 6, 5], [3, 4, 3], "B"),
    ([1, 3, 2], [3, 4, 5], "overlap"),       # one run of A was as bad as one of B
    ([0, 0, 0], [0, 0, 0], "same"),
    ([0], [7], "too few runs"),              # looks huge, but one run proves little
    ([0, 0, 0], [7, 7], "too few runs"),
])
def test_verdict(a, b, result):
    assert verdict(a, b) == result


def test_compare_counts_mistakes_by_field_and_in_total():
    rows = compare([report()] * 3, [report("b", term=99, lender=None)] * 3, LABELS)
    results = {name: (a, b, result) for name, a, b, result in rows}
    assert results["term"] == ([0, 0, 0], [1, 1, 1], "A")
    assert results["loan_amount"] == ([0, 0, 0], [0, 0, 0], "same")
    assert results["all fields"] == ([0, 0, 0], [2, 2, 2], "A")


def test_incomplete_runs_are_ignored():
    partial = {**report(), "results": {}}
    assert list(group_runs([report(), partial, report("b", "api_error")], LABELS)) == [("a", "p", "s")]


@pytest.fixture
def saved_runs(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("saved_runs", ROOT / "promptfoo" / "saved_runs.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "REPORTS", tmp_path)
    monkeypatch.setattr(module, "read_labels", lambda: LABELS)
    return module


def test_promptfoo_gets_the_newest_answer_and_marks_it(saved_runs, tmp_path):
    (tmp_path / "old.json").write_text(json.dumps({**report(), "started": "2026-01-01"}))
    (tmp_path / "new.json").write_text(json.dumps({**report(term=99), "started": "2026-01-02"}))
    answer = saved_runs.call_api("d0", {"config": {"model": "a", "prompt": "p"}}, {})
    mark = saved_runs.check_answer(answer["output"], {"vars": {"document": "d0"}})
    assert mark["pass"] is False and mark["reason"] == "term: wrong, gave 99, key says 12"
    assert mark["named_scores"] == {field: float(field != "term") for field in LOAN_FIELDS}


def test_promptfoo_is_told_when_there_is_no_saved_run(saved_runs):
    assert "error" in saved_runs.call_api("d0", {"config": {"model": "x", "prompt": "p"}}, {})
