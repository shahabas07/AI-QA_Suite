"""Milestone 2: the loan documents and their notes match. No API key needed."""
import re
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
DOCUMENTS = sorted((DATA / "documents").glob("*.txt"))


def read_notes():
    """Return {file name: [type, what is tricky, failure]} from data/README.md."""
    notes = {}
    for line in (DATA / "README.md").read_text(encoding="utf-8").splitlines():
        match = re.match(r"\| `(loan_\d+\.txt)` \|(.*)\|$", line)
        if match:
            name, rest = match.groups()
            assert name not in notes, f"{name} has two notes"
            notes[name] = [cell.strip() for cell in rest.split("|")]
    return notes


def test_there_are_twenty_documents():
    assert len(DOCUMENTS) == 20


def test_every_document_has_a_note_and_every_note_a_document():
    assert set(read_notes()) == {doc.name for doc in DOCUMENTS}


def test_every_note_is_filled_in():
    for name, cells in read_notes().items():
        assert len(cells) == 3 and all(cells), f"{name} has an incomplete note"


def test_documents_have_text_and_are_all_different():
    texts = [doc.read_text(encoding="utf-8").strip() for doc in DOCUMENTS]
    assert all(texts), "a document is empty"
    assert len(set(texts)) == len(texts), "two documents are identical"
