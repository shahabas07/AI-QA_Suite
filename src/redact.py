"""Remove personal numbers and contact details from a document before it leaves this computer.

The model does not need them to find the loan terms, and free providers may keep what
they are sent. This catches common written formats only. It does not remove names, which
the task needs, or addresses and dates of birth, which have no fixed format. So it lowers
the risk of real documents, but does not make them safe to send to a free provider.
"""
import re


def _is_card_number(digits):
    """The Luhn check, which real card numbers pass and most other numbers do not."""
    total = 0
    for position, digit in enumerate(reversed(digits)):
        value = int(digit) * (2 if position % 2 else 1)
        total += value - 9 if value > 9 else value
    return total % 10 == 0


PATTERNS = [
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("IBAN", re.compile(r"\b[A-Z]{2}\d{2}(?: ?[A-Z0-9]{4}){3,7}(?: ?[A-Z0-9]{1,3})?\b")),
    ("ID", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),            # US social security number
    ("ID", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),            # Indian PAN
    ("CARD", re.compile(r"\b\d(?:[ -]?\d){12,18}\b")),
    # Indian Aadhaar, but not when it is only part of a longer number
    ("ID", re.compile(r"(?<!\d)(?<!\d[ -])\d{4}[ -]\d{4}[ -]\d{4}(?![ -]?\d)")),
    ("PHONE", re.compile(r"\+\d(?:[ ()-]{0,2}\d){7,14}\b")),
    ("PHONE", re.compile(r"(?i)(?<=phone: )\d(?:[ ()-]{0,2}\d){6,14}\b")),
]


def redact(text):
    """Return (the text without personal numbers, how many were removed)."""
    removed = 0

    def replace(match, label):
        nonlocal removed
        if label == "CARD" and not _is_card_number(re.sub(r"\D", "", match[0])):
            return match[0]
        removed += 1
        return f"[{label} REMOVED]"

    for label, pattern in PATTERNS:
        text = pattern.sub(lambda match: replace(match, label), text)
    return text, removed
