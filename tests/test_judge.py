"""Milestone 9: the steps around the AI judge, tested with a fake model. No API key needed."""
import json
import os

import pytest
import requests

import src.extract
import src.judge as judge
from src.extract import StopRun

DOCUMENTS = ["loan_01.txt", "loan_02.txt", "loan_03.txt"]


class Fake:
    """Stands in for the web session: gives the same reply every time."""

    def __init__(self, text, status=200, finish_reason="stop"):
        self.sent, self.status = [], status
        self.body = {"choices": [{"finish_reason": finish_reason, "message": {"content": text}}]}
        if status != 200:
            self.body = {"error": {"code": status, "message": "fake"}}

    def post(self, url, json, timeout):
        self.sent.append(json)
        self.url = url
        response = requests.Response()
        response.status_code, response._content = self.status, __import__("json").dumps(self.body).encode()
        return response


@pytest.fixture(autouse=True)
def own_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(judge, "FOLDER", tmp_path)
    monkeypatch.setattr(src.extract.time, "sleep", lambda seconds: None)


def marks(*passed):
    return {f"d{n}": {"passed": p, "reason": "because"} for n, p in enumerate(passed)}


def test_agreement_separates_bad_summaries_from_good_ones():
    result = judge.agreement(marks(True, True, True, False, False), marks(True, True, False, False, True))
    assert (result["same"], result["all"]) == (3, 5)
    assert (result["bad_caught"], result["bad"]) == (1, 2)
    assert (result["good_accepted"], result["good"]) == (2, 3)
    assert result["different"] == ["d2", "d4"]


def test_a_judge_that_passes_everything_is_exposed():
    result = judge.agreement(marks(*[True] * 9, False), marks(*[True] * 10))
    assert result["same"] == 9        # 90% agreement sounds good
    assert result["bad_caught"] == 0  # but it caught none of the bad ones


def test_writing_continues_where_it_stopped():
    judge.save("summaries", {"loan_01.txt": {"summary": "kept"}})
    fake = Fake("A summary.")
    failed = judge.fill_in("summaries", DOCUMENTS, lambda d: judge.write_summary(fake, d), judge.WRITER)
    saved = judge.read("summaries")
    assert failed == [] and len(fake.sent) == 2
    assert [saved[d]["summary"] for d in DOCUMENTS] == ["kept", "A summary.", "A summary."]


def test_unfinished_reply_is_not_saved_and_says_why(capsys):
    fake = Fake("Half a summ", finish_reason="length")
    assert judge.fill_in("summaries", DOCUMENTS, lambda d: judge.write_summary(fake, d), judge.WRITER)
    assert judge.read("summaries") == {}
    assert "no complete reply: length" in capsys.readouterr().out


def test_bad_key_stops_early():
    fake = Fake("", status=401)
    with pytest.raises(StopRun):
        judge.fill_in("summaries", [f"loan_{n:02}.txt" for n in range(1, 21)],
                      lambda d: judge.write_summary(fake, d), judge.WRITER)
    assert len(fake.sent) <= judge.WORKERS


@pytest.mark.parametrize("model, wait", [(judge.WRITER, src.extract.SECONDS_BETWEEN_REQUESTS),
                                         (judge.JUDGE, src.extract.GROQ_SECONDS_BETWEEN_REQUESTS)])
def test_requests_are_paced_for_the_service_that_gets_them(monkeypatch, model, wait):
    waits = []
    monkeypatch.setattr(judge.time, "sleep", waits.append)
    judge.fill_in("marks", DOCUMENTS, lambda d: {"done": True}, model)
    assert waits == [wait, wait]


def test_scoring_by_hand_saves_each_mark_and_can_be_continued(capsys):
    summaries = {d: {"summary": f"about {d}"} for d in DOCUMENTS}
    replies = iter(["x", "p", "f", "wrong amount", "q"])  # "x" is not an option, so it asks again
    judge.score_by_hand(summaries, lambda question: next(replies))
    assert judge.read("human_scores") == {"loan_01.txt": {"passed": True, "reason": ""},
                                          "loan_02.txt": {"passed": False, "reason": "wrong amount"}}
    judge.score_by_hand(summaries, lambda question: "p")
    assert set(judge.read("human_scores")) == set(DOCUMENTS)


@pytest.fixture
def deepeval():
    os.environ["DEEPEVAL_TELEMETRY_OPT_OUT"] = "YES"
    try:
        import deepeval
    except ModuleNotFoundError:
        if os.getenv("CI"):
            pytest.fail("DeepEval is not installed, so the judge was not tested")
        pytest.skip("needs DeepEval: pip install -r requirements-judge.txt")
    return deepeval


@pytest.mark.parametrize("score, passed", [(1, True), (0, False)])
def test_judge_marks_through_deepeval_with_one_request(deepeval, score, passed):
    fake = Fake(json.dumps({"reason": "because", "score": score}))
    mark = judge.mark_summary(fake, "loan_01.txt", "THE SUMMARY")
    assert (mark["passed"], mark["reason"]) == (passed, "because")
    [request] = fake.sent
    prompt = request["messages"][0]["content"]
    assert judge.JUDGE != judge.WRITER
    assert fake.url == src.extract.GROQ_URL and judge.JUDGE == "groq/" + request["model"]
    assert "THE SUMMARY" in prompt and "Amelia Hartwell" in prompt  # it sees both texts
    assert all(rule in prompt for rule in judge.RULES)


def test_judge_reply_in_the_wrong_format_is_not_a_mark(deepeval):
    with pytest.raises(ValueError):
        judge.mark_summary(Fake("Looks fine to me!"), "loan_01.txt", "THE SUMMARY")
