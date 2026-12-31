"""Optional step: document search. Needs no API key. One test needs RAGAS."""
import json
import os

import pytest

from src.search import QUESTIONS, Search, expected_passage, load_passages, ragas_scores

PASSAGES = {
    "a.txt#1": "Loan for Ann Lee",
    "a.txt#2": "The interest rate is 5%",
    "b.txt#1": "Loan for Bob Ray",
    "b.txt#2": "The interest rate is 9%",
}


def test_the_passage_sharing_the_most_words_comes_first():
    assert Search(PASSAGES).find("Is the interest rate 9%?")[0] == "b.txt#2"


def test_adding_the_opening_tells_two_loans_apart():
    found = Search(PASSAGES, add_opening=True).find("What is the interest rate for Bob Ray?", 4)
    assert found.index("b.txt#2") < found.index("a.txt#2")


def test_a_question_with_no_matching_word_finds_nothing():
    assert Search(PASSAGES).find("What is the zebra?") == []


def test_only_the_number_asked_for_is_returned():
    assert len(Search(PASSAGES).find("loan interest rate", how_many=2)) == 2


def test_every_question_has_exactly_one_answer_passage():
    passages = load_passages()
    for item in json.loads(QUESTIONS.read_text(encoding="utf-8")):
        assert expected_passage(item, passages)


@pytest.mark.parametrize("found, expected, scores", [
    (["a", "b"], ["a"], (1, 0.5)),
    (["b", "c"], ["a"], (0, 0)),
    ([], ["a"], (0, 0)),
])
def test_ragas_scores(found, expected, scores):
    try:
        import ragas  # noqa: F401
    except ModuleNotFoundError:
        if os.getenv("NEEDS_RAGAS"):
            raise
        pytest.skip("needs requirements-retrieval.txt")
    assert ragas_scores(found, expected) == pytest.approx(scores)
