"""The fields we ask the model to extract from every loan agreement.

The labels, the extraction script and the scorer all read this one list and
these format rules, so they cannot drift apart.
"""
from datetime import date

LOAN_FIELDS = (
    "borrower_name",
    "lender",
    "loan_amount",
    "interest_rate",
    "start_date",
    "term",
)


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def is_valid(field, value):
    """Is this value in the agreed format? Says nothing about whether it is right."""
    if value is None:  # the document does not give it
        return True
    if field == "loan_amount":
        return _is_number(value) and value > 0
    if field == "interest_rate":
        if isinstance(value, str):  # a formula, not a number typed in quotes
            return "rate" in value.lower()
        return _is_number(value) and 0 <= value < 100
    if field == "term":
        return type(value) is int and value > 0
    if field == "start_date":
        try:
            return date.fromisoformat(value).isoformat() == value
        except (TypeError, ValueError):
            return False
    return isinstance(value, str) and value != "" and value == value.strip()
