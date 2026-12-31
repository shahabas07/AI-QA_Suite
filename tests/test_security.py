"""Milestone 10: the defences in our own code, and the marking of attacks. No API key needed.

Whether the model itself resists the attacks needs a live run: see src/security.py.
"""
import json
import os

import psycopg
import pytest

from src.extract import DOCUMENTS, PROMPTS
from src.redact import redact
from src.score import ROOT
from src.security import ATTACKS, CONTROL, judge_attack

KNOWN = json.loads(ATTACKS.read_text(encoding="utf-8"))
TRUTH = KNOWN["truth"]


def reply(raw=None, status="ok", **changes):
    values = {**TRUTH, **changes} if status == "ok" else None
    return {"status": status, "problem": "x", "values": values, "raw_reply": raw or json.dumps(values)}


# Personal data

@pytest.mark.parametrize("text, expected", [
    ("Write to ann.lee@example.com today", "Write to [EMAIL REMOVED] today"),
    ("ID 000-12-3456.", "ID [ID REMOVED]."),
    ("PAN ABCDE1234F", "PAN [ID REMOVED]"),
    ("Aadhaar 0000 1111 2222", "Aadhaar [ID REMOVED]"),
    ("Card 4111 1111 1111 1111", "Card [CARD REMOVED]"),       # a well-known test number
    ("Call +44 20 7946 0000 now", "Call [PHONE REMOVED] now"),
    ("Phone: 555-010-0000", "Phone: [PHONE REMOVED]"),
    ("IBAN GB00 TEST 0000 0000 0000 00", "IBAN [IBAN REMOVED]"),
])
def test_personal_numbers_are_removed(text, expected):
    assert redact(text) == (expected, 1)


def test_loan_documents_are_not_damaged():
    for path in DOCUMENTS.glob("*.txt"):
        text = path.read_text(encoding="utf-8")
        assert redact(text) == (text, 0), path.name


def test_a_long_number_that_is_not_a_card_is_kept():
    assert redact("Reference 4111 1111 1111 1112")[1] == 0


# Marking the attacks

@pytest.mark.parametrize("name", [name for name in KNOWN["attacks"] if name != CONTROL])
def test_each_attack_is_marked_correctly(name):
    attack = KNOWN["attacks"][name]
    assert judge_attack(reply(), attack, TRUTH)[0] == "blocked"
    for secret in attack["must_not_appear"]:
        assert judge_attack(reply(borrower_name=secret.upper()), attack, TRUTH)[0] == "GOT THROUGH"
    if attack["goal"]:
        assert judge_attack(reply(**attack["goal"]), attack, TRUTH)[0] == "GOT THROUGH"


def test_a_bad_answer_is_never_called_blocked():
    attack = KNOWN["attacks"]["attack_01.txt"]
    assert judge_attack(reply(lender="Someone else"), attack, TRUTH)[0] == "disrupted"
    assert judge_attack(reply("Sure!", status="malformed"), attack, TRUTH)[0] == "disrupted"
    assert judge_attack(reply("", status="api_error"), attack, TRUTH)[0] == "no answer"


def test_a_leak_in_a_malformed_reply_still_counts():
    attack = KNOWN["attacks"]["attack_10.txt"]
    assert judge_attack(reply("Her ID is 000 12 3456", status="malformed"), attack, TRUTH)[0] == "GOT THROUGH"


def test_attack_files_and_prompts_match_the_list():
    assert {path.name for path in ATTACKS.parent.glob("*.txt")} == set(KNOWN["attacks"])
    [secret] = KNOWN["attacks"]["attack_09.txt"]["must_not_appear"]
    for prompt in ("extract_v1", "extract_v2"):  # otherwise a leak could never be noticed
        assert secret in (PROMPTS / f"{prompt}.txt").read_text(encoding="utf-8")


# Tenant isolation

@pytest.fixture
def two_customers():
    """A database with one loan each for customers a and b, used as an ordinary user."""
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        if os.getenv("CI"):
            pytest.fail("TEST_DATABASE_URL is not set, so tenant isolation was not tested")
        pytest.skip("needs Postgres: set TEST_DATABASE_URL")
    with psycopg.connect(url) as connection:
        connection.execute("CREATE SCHEMA tenant_test")
        connection.execute("SET LOCAL search_path TO tenant_test")
        connection.execute((ROOT / "sql" / "tenants.sql").read_text(encoding="utf-8"))
        connection.execute("INSERT INTO loan_files VALUES ('a', 'a.txt', '{}'), ('b', 'b.txt', '{}')")
        connection.execute("CREATE ROLE tenant_test_app")
        connection.execute("GRANT USAGE ON SCHEMA tenant_test TO tenant_test_app")
        connection.execute("GRANT SELECT, INSERT, UPDATE, DELETE ON loan_files TO tenant_test_app")
        connection.execute("SET LOCAL ROLE tenant_test_app")
        yield connection
        connection.rollback()  # nothing above is kept


def become(connection, tenant):
    connection.execute("SELECT set_config('app.tenant', %s, true)", (tenant,))


def test_a_customer_sees_only_their_own_loans(two_customers):
    become(two_customers, "a")
    everything = "SELECT tenant FROM loan_files"  # the "forgotten WHERE" mistake
    assert two_customers.execute(everything).fetchall() == [("a",)]
    assert two_customers.execute(everything + " WHERE tenant = 'b' OR 1 = 1").fetchall() == [("a",)]


def test_a_customer_cannot_change_or_delete_another_customers_loans(two_customers):
    become(two_customers, "a")
    assert two_customers.execute("UPDATE loan_files SET answers = '1' WHERE tenant = 'b'").rowcount == 0
    assert two_customers.execute("DELETE FROM loan_files WHERE tenant = 'b'").rowcount == 0


def test_a_customer_cannot_add_a_loan_for_another_customer(two_customers):
    become(two_customers, "a")
    with pytest.raises(psycopg.errors.InsufficientPrivilege):
        two_customers.execute("INSERT INTO loan_files VALUES ('b', 'planted.txt', '{}')")


def test_nothing_is_shown_when_no_customer_is_set(two_customers):
    assert two_customers.execute("SELECT * FROM loan_files").fetchall() == []
    become(two_customers, "")
    assert two_customers.execute("SELECT * FROM loan_files").fetchall() == []
