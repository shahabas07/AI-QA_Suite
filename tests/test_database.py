"""Milestone 6: SQL and Python give the same scores. Needs Postgres, but no API key.

Set TEST_DATABASE_URL to run these. GitHub Actions always does. They use a schema of
their own, which is deleted afterwards, so real results are never touched.
"""
import os
import random

import psycopg
import pytest

from src.database import ROOT, connect, disagreements, load
from src.fields import LOAN_FIELDS

SCHEMA = "loan_eval_test"
KEY = {"borrower_name": "Ann Lee", "lender": "Test Bank Inc.", "loan_amount": 1000,
       "interest_rate": 5.5, "start_date": "2026-01-31", "term": 12}
# Values that are right, nearly right, wrong or absent, to try in every combination.
CHOICES = {
    "borrower_name": ["Ann Lee", "ANN  LEE", "Ann Leigh", None],
    "lender": ["Test Bank Inc.", "test bank inc", "Test Bank", None],
    "loan_amount": [1000, 1000.0, 100, None],
    "interest_rate": [0, 5.5, 5.55, "Prime Rate + 2%", "prime rate plus 2%", None],
    "start_date": ["2026-01-31", "2026-01-13", None],
    "term": [12, 120, None],
}


@pytest.fixture
def database():
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        if os.getenv("CI"):
            pytest.fail("TEST_DATABASE_URL is not set, so the SQL was not tested")
        pytest.skip("needs Postgres: set TEST_DATABASE_URL")
    connection = connect(url, SCHEMA)
    yield connection
    connection.rollback()
    connection.execute(f"DROP SCHEMA {SCHEMA} CASCADE")
    connection.commit()
    connection.close()


def make_labels(documents):
    return {name: {"fields": {f: {"value": v} for f, v in values.items()}} for name, values in documents.items()}


def make_report(answers, started="2026-01-01T00:00:00+00:00"):
    """Each answer is a dict of values, or a status such as "malformed"."""
    results = {name: {"status": a, "values": None} if isinstance(a, str) else {"status": "ok", "values": a}
               for name, a in answers.items()}
    return {"started": started, "model": "m", "effort": "e", "prompt": "p", "prompt_sha256": "s",
            "results": results}


def count(database, table):
    return database.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def test_sql_and_python_agree_on_many_kinds_of_answer(database):
    pick = random.Random(6)
    def any_values():
        return {field: pick.choice(CHOICES[field]) for field in LOAN_FIELDS}
    names = [f"d{number}" for number in range(300)]
    labels = make_labels({name: any_values() for name in names})
    report = make_report({name: pick.choice([any_values()] * 8 + ["malformed", "refused", "api_error"])
                          for name in names})
    load(database, [report], labels)

    assert disagreements(database, [report], labels) == []
    kinds = {row[0] for row in database.execute("SELECT DISTINCT verdict FROM verdicts")}
    assert kinds == {"right", "wrong", "missed", "made_up", "empty"}  # the test covered them all


def test_a_changed_answer_is_noticed(database):
    labels, report = make_labels({"d0": KEY}), make_report({"d0": KEY})
    load(database, [report], labels)
    database.execute("UPDATE answers SET value = '99' WHERE field = 'term'")
    assert len(disagreements(database, [report], labels)) == 1


def test_loading_a_run_again_replaces_it(database):
    labels, report = make_labels({"d0": KEY}), make_report({"d0": KEY})
    load(database, [report], labels)
    load(database, [report], labels)
    assert (count(database, "runs"), count(database, "replies"), count(database, "answers")) == (1, 1, 6)


def test_a_failed_load_saves_nothing(database):
    labels = make_labels({"d0": KEY})
    good, bad = make_report({"d0": KEY}), make_report({"d0": "no_such_status"}, "2026-01-02T00:00:00+00:00")
    with pytest.raises(psycopg.errors.CheckViolation):
        load(database, [good, bad], labels)
    assert count(database, "runs") == 0


def test_an_answer_for_an_unknown_document_is_rejected(database):
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        load(database, [make_report({"not_in_the_key": KEY})], make_labels({"d0": KEY}))


@pytest.mark.parametrize("name", ["worst_fields", "hardest_documents", "compare_models"])
def test_saved_queries_run(database, name):
    load(database, [make_report({"d0": {**KEY, "term": 99}})], make_labels({"d0": KEY}))
    rows = database.execute((ROOT / "sql" / f"{name}.sql").read_text(encoding="utf-8")).fetchall()
    assert len(rows) == 1
