"""Find the passage that answers a question, and score how well that works with RAGAS.

    python -m src.search ask "Can Amelia Hartwell repay early?"
    python -m src.search evaluate          needs requirements-retrieval.txt (see that file)

This is the "retrieval" half of a question-answering system: if the right passage is not
found, no model can answer correctly from it. It uses BM25, a standard way to rank text by
shared words, where rare words count more. It makes no model requests, so it is free.

The two RAGAS scores used here only compare passage numbers, so they need no AI judge:
    context recall      was the passage with the answer among those found?
    context precision   how many of the found passages were needed?
"""
import argparse
import asyncio
import json
import math
import os
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOCUMENTS = ROOT / "data" / "documents"
QUESTIONS = ROOT / "data" / "questions.json"
HOW_MANY = 3
OPENING = 400  # characters from the start of a document, where the names usually are
COMMON = set("a an and are as at be by can do does for from how if in is it of on or s the they to "
             "what when who will with".split())


def words(text):
    return re.findall(r"[a-z0-9]+", text.lower())


def load_passages(folder=DOCUMENTS):
    """Split every document at its blank lines. Returns {"loan_01.txt#1": text}."""
    passages = {}
    for path in sorted(folder.glob("*.txt")):
        parts = [part.strip() for part in re.split(r"\n\s*\n", path.read_text(encoding="utf-8"))]
        passages.update({f"{path.name}#{n}": part for n, part in enumerate(filter(None, parts), 1)})
    return passages


class Search:
    """BM25 over passages.

    A passage such as "Interest is 6.5%" does not say whose loan it is. With add_opening,
    each passage is indexed together with the start of its document, which usually does.
    That sounded better but found fewer answers here, so it is off. `evaluate` shows both.
    """

    def __init__(self, passages, add_opening=False):
        self.passages = passages
        openings = {}
        for name, text in passages.items():
            document = name.split("#")[0]
            openings[document] = (openings.get(document, "") + " " + text)[:OPENING]
        self.counts = {name: Counter(words((openings[name.split("#")[0]] + " " if add_opening else "") + text))
                       for name, text in passages.items()}
        self.average = sum(c.total() for c in self.counts.values()) / max(len(self.counts), 1)
        self.found_in = Counter(word for counts in self.counts.values() for word in counts)

    def score(self, name, query, k=1.5, b=0.75):  # the usual settings for BM25
        counts, total = self.counts[name], 0
        for word in query:
            if counts[word]:
                n = self.found_in[word]
                rarity = math.log(1 + (len(self.counts) - n + 0.5) / (n + 0.5))
                length = 1 - b + b * counts.total() / self.average
                total += rarity * counts[word] * (k + 1) / (counts[word] + k * length)
        return total

    def find(self, question, how_many=HOW_MANY):
        """Return the names of the best passages, best first. Empty if no word matches."""
        query = set(words(question)) - COMMON
        scores = {name: self.score(name, query) for name in self.passages}
        best = sorted((name for name in scores if scores[name] > 0), key=lambda name: (-scores[name], name))
        return best[:how_many]


def expected_passage(item, passages):
    """Find the one passage of the document that contains the answer."""
    quote = " ".join(item["answer_quote"].split())
    [name] = [name for name, text in passages.items()
              if name.startswith(item["document"] + "#") and quote in " ".join(text.split())]
    return name


def ragas_scores(found, expected):
    """Return (recall, precision) from RAGAS for one question."""
    os.environ.setdefault("RAGAS_DO_NOT_TRACK", "true")
    from ragas import SingleTurnSample
    from ragas.metrics import IDBasedContextPrecision, IDBasedContextRecall
    if not found:
        return 0.0, 0.0  # RAGAS gives "not a number" here, which would hide the failure
    sample = SingleTurnSample(retrieved_context_ids=found, reference_context_ids=expected)

    async def both():
        return (await IDBasedContextRecall().single_turn_ascore(sample),
                await IDBasedContextPrecision().single_turn_ascore(sample))
    return asyncio.run(both())


def evaluate():
    passages = load_passages()
    questions = json.loads(QUESTIONS.read_text(encoding="utf-8"))
    print(f"{len(questions)} questions, {len(passages)} passages, {HOW_MANY} passages found per question\n")
    for title, add_opening in (("Passages alone", False), ("Passages with the document's opening", True)):
        search, results = Search(passages, add_opening), []
        for item in questions:
            found, expected = search.find(item["question"]), expected_passage(item, passages)
            results.append((item["question"], expected, found, *ragas_scores(found, [expected])))
        recall, precision = (sum(row[i] for row in results) / len(results) for i in (3, 4))
        print(f"{title}: recall {recall:.0%}, precision {precision:.0%}")
        for question, expected, found, hit, _ in results:
            if not hit:
                print(f"  missed: {question}\n          wanted {expected}, found {', '.join(found) or 'nothing'}")
        print()
    print(f"Each question needs one passage and {HOW_MANY} are found, so precision cannot exceed "
          f"{1 / HOW_MANY:.0%}.")


def main():
    parser = argparse.ArgumentParser(description="Search the loan documents.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ask").add_argument("question")
    commands.add_parser("evaluate")
    args = parser.parse_args()
    if args.command == "ask":
        search = Search(load_passages())
        for name in search.find(args.question):
            print(f"{name}\n{search.passages[name]}\n")
        return
    try:
        evaluate()
    except ModuleNotFoundError:
        sys.exit("RAGAS is not installed here. See requirements-retrieval.txt.")


if __name__ == "__main__":
    main()
