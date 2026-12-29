"""Milestone 5: the scoring arithmetic, checked on small made-up runs. No API key needed."""
import pytest

from src.fields import LOAN_FIELDS
from src.score import judge, score

KEY = {"borrower_name": "Ann Lee", "lender": "Test Bank Inc.", "loan_amount": 1000,
       "interest_rate": 5.5, "start_date": "2026-01-31", "term": 12}


def labels(*documents, reviewed=True):
    return {f"d{n}": {"reviewed": reviewed, "fields": {f: {"value": v} for f, v in values.items()}}
            for n, values in enumerate(documents)}


def report(*answers, **settings):
    """Each answer is a dict of values, or a status such as "malformed"."""
    results = {f"d{n}": {"status": a, "values": None} if isinstance(a, str) else {"status": "ok", "values": a}
               for n, a in enumerate(answers)}
    return {"started": "now", "model": "m", "effort": "e", "prompt": "p", "prompt_sha256": "s",
            "results": results, **settings}


def precision_recall(summary, field):
    return summary["fields"][field]["precision"], summary["fields"][field]["recall"]


@pytest.mark.parametrize("field, given, expected, verdict", [
    ("lender", "test  BANK inc", "Test Bank Inc.", "right"),
    ("lender", "Test Bank", "Test Bank Inc.", "wrong"),
    ("loan_amount", 1000.0, 1000, "right"),
    ("loan_amount", 100, 1000, "wrong"),
    ("interest_rate", 0, 0, "right"),
    ("interest_rate", None, 0, "missed"),
    ("interest_rate", 0, None, "made_up"),
    ("interest_rate", "Prime Rate plus 2%", "Prime Rate + 2%", "right"),
    ("interest_rate", 2, "Prime Rate + 2%", "wrong"),
    ("term", None, None, "empty"),
])
def test_each_value_goes_in_the_right_group(field, given, expected, verdict):
    assert judge(field, given, expected) == verdict


def test_perfect_run():
    summary = score([report(KEY)], labels(KEY))
    assert all(precision_recall(summary, field) == (1, 1) for field in LOAN_FIELDS)
    assert summary["mistakes"] == []


def test_made_up_value_lowers_precision_but_not_recall():
    summary = score([report(KEY, KEY)], labels(KEY, {**KEY, "start_date": None}))
    assert precision_recall(summary, "start_date") == (0.5, 1)


def test_missed_value_lowers_recall_but_not_precision():
    summary = score([report(KEY, {**KEY, "term": None})], labels(KEY, KEY))
    assert precision_recall(summary, "term") == (1, 0.5)


def test_wrong_value_lowers_both():
    summary = score([report(KEY, {**KEY, "term": 99})], labels(KEY, KEY))
    assert precision_recall(summary, "term") == (0.5, 0.5)


def test_malformed_reply_counts_as_missed():
    summary = score([report(KEY, "malformed")], labels(KEY, KEY))
    assert precision_recall(summary, "lender") == (1, 0.5)


def test_unanswered_document_is_left_out_and_reported():
    summary = score([report(KEY, "api_error")], labels(KEY, KEY))
    assert precision_recall(summary, "lender") == (1, 1)
    assert summary["unanswered"] == [["d1"]]


def test_nothing_to_measure_is_not_shown_as_a_score():
    nothing = dict.fromkeys(LOAN_FIELDS)
    assert precision_recall(score([report(nothing)], labels(nothing)), "term") == (None, None)


def test_several_runs_are_combined_and_also_kept_apart():
    summary = score([report(KEY), report({**KEY, "term": 99})], labels(KEY))
    assert precision_recall(summary, "term") == (0.5, 0.5)
    assert [run["recall"] for run in summary["fields"]["term"]["per_run"]] == [1, 0]


@pytest.mark.parametrize("reports, key", [
    ([report(KEY)], labels(KEY, reviewed=False)),
    ([report(KEY)], labels(KEY, KEY)),
    ([report(KEY), report(KEY, model="other")], labels(KEY)),
    ([report(KEY), report(KEY, prompt_sha256="edited")], labels(KEY)),
])
def test_runs_that_cannot_be_scored_fairly_are_rejected(reports, key):
    with pytest.raises(ValueError):
        score(reports, key)
