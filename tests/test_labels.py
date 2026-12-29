"""Milestone 3: the answer key is complete and well formed. No API key needed.

These tests cannot tell whether a value is right. Only a person's review can.
"""
import json
from datetime import date
from pathlib import Path

import pytest

from src.fields import LOAN_FIELDS

ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS = ROOT / "data" / "documents"
LABELS = json.loads((ROOT / "labels" / "labels.json").read_text(encoding="utf-8"))


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_valid(field, value):
    if value is None:
        return True
    if field == "loan_amount":
        return is_number(value) and value > 0
    if field == "interest_rate":
        if isinstance(value, str):  # a formula, not a number typed in quotes
            return "Rate" in value
        return is_number(value) and 0 <= value < 100
    if field == "term":
        return type(value) is int and value > 0
    if field == "start_date":
        try:
            return date.fromisoformat(value).isoformat() == value
        except (TypeError, ValueError):
            return False
    return isinstance(value, str) and value != "" and value == value.strip()


def test_every_document_has_labels():
    assert set(LABELS) == {doc.name for doc in DOCUMENTS.glob("*.txt")}


@pytest.mark.parametrize("name", LABELS)
def test_labels_are_well_formed(name):
    fields = LABELS[name]["fields"]
    assert tuple(fields) == LOAN_FIELDS
    text = " ".join((DOCUMENTS / name).read_text(encoding="utf-8").split())
    for field, label in fields.items():
        assert is_valid(field, label["value"]), f"{field}: bad value {label['value']!r}"
        quote = " ".join(label["quote"].split())
        assert quote and quote in text, f"{field}: quote is not in the document"


def test_every_document_is_reviewed_by_a_person():
    waiting = [name for name, label in LABELS.items() if label["reviewed"] is not True]
    if waiting:
        pytest.skip(f"{len(waiting)} of {len(LABELS)} documents still need review")
