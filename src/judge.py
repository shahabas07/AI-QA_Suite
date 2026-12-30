"""Check whether an AI judge marks loan summaries the way a person does.

    python -m src.judge write     a small model writes a summary of each document
    python -m src.judge score     you mark each summary: pass or fail
    python -m src.judge mark      the AI judge marks the same summaries, using DeepEval
    python -m src.judge agree     compare the judge's marks with yours

"write" and "mark" use one free request per document. Every step saves as it goes and
continues where it stopped. "agree" shows nothing until you have marked every summary,
so the judge's opinion cannot influence yours. The judge is a different model from the
writer, because a model may go easy on its own work.

"mark" needs DeepEval: pip install -r requirements-judge.txt
"""
import argparse
import json
import os
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import requests
from dotenv import load_dotenv

from src.extract import (DOCUMENTS, EFFORT, MAX_TOKENS, PROMPTS, RETRY_WAIT, ROOT,
                         SECONDS_BETWEEN_REQUESTS, WORKERS, StopRun, send)

WRITER = "liquid/lfm-3-1.7b:free"
JUDGE = "nvidia/nemotron-3.5-super-vl:free"
FOLDER = ROOT / "judge"

# You and the judge follow the same rules.
RULES = [
    "Every fact in the summary must match the document.",
    "The summary must give the lender, loan amount, interest rate, start date and length of the "
    "loan. If the document does not give one of these, the summary must say so.",
    "The summary must not add anything that the document does not say.",
]


def read(name):
    path = FOLDER / f"{name}.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}


def save(name, content):
    FOLDER.mkdir(exist_ok=True)
    text = json.dumps(dict(sorted(content.items())), indent=2, ensure_ascii=False) + "\n"
    (FOLDER / f"{name}.json").write_text(text, encoding="utf-8")


def document_text(name):
    return (DOCUMENTS / name).read_text(encoding="utf-8")


def ask(session, model, messages, **settings):
    """Return the model's reply as text. Raises ValueError if it gave no complete reply."""
    body = {"model": model, "max_tokens": MAX_TOKENS, "temperature": 0, "reasoning": {"effort": EFFORT},
            "provider": {"require_parameters": True}, "messages": messages, **settings}
    reply, problem = send(session, body)
    if reply is None:
        time.sleep(RETRY_WAIT)
        reply, problem = send(session, body)
    if reply is None:
        raise ValueError(problem)
    choice = (reply.get("choices") or [{}])[0]
    text = (choice.get("message") or {}).get("content")
    if choice.get("finish_reason") != "stop" or not text:
        raise ValueError(f"no complete reply: {choice.get('finish_reason')}")
    return text


def fill_in(name, documents, work):
    """Save work(document) for each document that has no entry yet. Return those that failed."""
    done, failed = read(name), []
    todo = [document for document in documents if document not in done]
    lock, stopped = threading.Lock(), threading.Event()

    def paced(document):
        with lock:
            if document != todo[0] and not stopped.is_set():
                time.sleep(SECONDS_BETWEEN_REQUESTS)
        if stopped.is_set():
            return None
        try:
            return work(document)
        except StopRun:
            stopped.set()
            raise

    with ThreadPoolExecutor(WORKERS) as pool:
        waiting = {pool.submit(paced, document): document for document in todo}
        for finished in as_completed(waiting):
            document = waiting[finished]
            try:
                result = finished.result()
            except ValueError as problem:  # this document only; the others can go on
                failed.append(document)
                print(f"{document}  no usable reply: {str(problem)[:200]}", flush=True)
                continue
            if result:  # None: not sent, because the run is stopping
                done[document] = result
                save(name, done)
                print(f"{document}  done", flush=True)
    return failed


def write_summary(session, document):
    prompt = (PROMPTS / "summarise_v1.txt").read_text(encoding="utf-8")
    text = ask(session, WRITER, [{"role": "system", "content": prompt},
                                 {"role": "user", "content": document_text(document)}])
    return {"writer": WRITER, "prompt": "summarise_v1", "summary": text.strip()}


def mark_summary(session, document, summary):
    """Have the judge mark one summary with DeepEval's G-Eval, as a plain pass or fail."""
    os.environ.setdefault("DEEPEVAL_TELEMETRY_OPT_OUT", "YES")
    from deepeval.metrics import GEval
    from deepeval.models import DeepEvalBaseLLM
    from deepeval.test_case import LLMTestCase, SingleTurnParams

    class OpenRouterJudge(DeepEvalBaseLLM):
        def load_model(self):
            return self

        def get_model_name(self):
            return JUDGE

        def generate(self, prompt, schema):
            shape = {**schema.model_json_schema(), "additionalProperties": False}
            text = ask(session, JUDGE, [{"role": "user", "content": prompt}], response_format={
                "type": "json_schema", "json_schema": {"name": "mark", "strict": True, "schema": shape}})
            return schema.model_validate_json(text)

        async def a_generate(self, prompt, schema):
            return self.generate(prompt, schema)

    metric = GEval(
        name="Faithful and complete", evaluation_steps=RULES, model=OpenRouterJudge(JUDGE),
        evaluation_params=[SingleTurnParams.INPUT, SingleTurnParams.ACTUAL_OUTPUT],
        strict_mode=True, async_mode=False)  # strict: the score is 1 or 0, nothing between
    metric.measure(LLMTestCase(input=document_text(document), actual_output=summary),
                   _show_indicator=False)
    return {"judge": JUDGE, "passed": metric.score == 1, "reason": metric.reason}


def score_by_hand(summaries, answer=input):
    """Show each unmarked summary next to its document and save the person's mark."""
    marks = read("human_scores")
    todo = [document for document in summaries if document not in marks]
    print("A summary passes only if it follows all of these rules:")
    for rule in RULES:
        print(f"  - {rule}")
    for number, document in enumerate(todo, 1):
        print(f"\n{'=' * 78}\n{number} of {len(todo)}: {document}\n{'=' * 78}\n{document_text(document)}")
        print(f"{'-' * 30} SUMMARY {'-' * 30}\n{summaries[document]['summary']}\n")
        while (choice := answer("Pass or fail? (p / f, or q to stop): ").strip().lower()) not in ("p", "f", "q"):
            pass
        if choice == "q":
            break
        reason = "" if choice == "p" else answer("What is wrong with it? ").strip()
        marks[document] = {"passed": choice == "p", "reason": reason}
        save("human_scores", marks)
    print(f"\nMarked {len(marks)} of {len(summaries)}.")


def agreement(human, judge):
    """Compare two sets of marks for the same summaries."""
    pairs = [(human[document]["passed"], judge[document]["passed"]) for document in human]
    bad, good = [j for h, j in pairs if not h], [j for h, j in pairs if h]
    return {
        "same": sum(h == j for h, j in pairs), "all": len(pairs),
        "bad_caught": bad.count(False), "bad": len(bad),
        "good_accepted": good.count(True), "good": len(good),
        "different": [document for document in human if human[document]["passed"] != judge[document]["passed"]],
    }


def print_agreement(human, judge):
    result = agreement(human, judge)
    def share(part, whole):
        return f"{part} of {whole}" + (f" ({part / whole:.0%})" if whole else "")
    print(f"Same mark:                    {share(result['same'], result['all'])}")
    print(f"Bad summaries it caught:      {share(result['bad_caught'], result['bad'])}")
    print(f"Good summaries it accepted:   {share(result['good_accepted'], result['good'])}")
    if not result["bad"] or not result["good"]:
        print("\nYou gave every summary the same mark, so this cannot show whether the judge can "
              "tell good from bad.")
    for document in result["different"]:
        you, it = human[document], judge[document]
        print(f"\n{document}: you said {'pass' if you['passed'] else 'fail'}, "
              f"the judge said {'pass' if it['passed'] else 'fail'}")
        print(f"  you:   {you['reason'] or '-'}\n  judge: {it['reason']}")


def main():
    parser = argparse.ArgumentParser(description="Check an AI judge against a person.")
    parser.add_argument("step", choices=["write", "score", "mark", "agree"])
    parser.add_argument("--limit", type=int, help="only the first N documents")
    args = parser.parse_args()
    documents = sorted(path.name for path in DOCUMENTS.glob("*.txt"))[:args.limit]
    summaries = read("summaries")

    if args.step != "write" and not summaries:
        sys.exit("There are no summaries yet. Run the write step first.")
    if args.step == "score":
        score_by_hand(summaries)
        return
    if args.step == "agree":
        human, judge = read("human_scores"), read("judge_scores")
        if not set(human) == set(judge) == set(summaries):
            sys.exit(f"Not ready: {len(summaries)} summaries, {len(human)} marked by you, "
                     f"{len(judge)} marked by the judge.")
        print_agreement(human, judge)
        return

    load_dotenv(ROOT / ".env")
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        sys.exit("No API key found. Add OPENROUTER_API_KEY=your-key to .env and save the file.")
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {key}"
    try:
        if args.step == "write":
            failed = fill_in("summaries", documents, lambda d: write_summary(session, d))
        else:
            failed = fill_in("judge_scores", [d for d in documents if d in summaries],
                             lambda d: mark_summary(session, d, summaries[d]["summary"]))
    except StopRun as problem:
        sys.exit(str(problem))
    except ModuleNotFoundError:
        sys.exit("DeepEval is not installed. Run: pip install -r requirements-judge.txt")
    if failed:
        sys.exit(f"{len(failed)} without a usable reply. Run the same command again to retry only those.")


if __name__ == "__main__":
    main()
