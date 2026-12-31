"""Optional step: the agent. A scripted stand-in plays the model, so no API key is needed."""
import json

import pytest

import src.agent as agent
from src.search import load_passages


def call(tool, **arguments):
    return {"id": "1", "type": "function", "function": {"name": tool, "arguments": json.dumps(arguments)}}


def reply(*calls, text=None, reason=None):
    message = {"role": "assistant", "content": text}
    if calls:
        message["tool_calls"] = list(calls)
    return {"choices": [{"message": message, "finish_reason": reason or ("tool_calls" if calls else "stop")}]}


@pytest.fixture
def play(monkeypatch):
    """Run the agent against scripted replies. Returns (record, the requests that were sent)."""
    monkeypatch.setattr(agent, "retry_wait", lambda model: 0)

    def run(*replies, question="?"):
        script, sent = iter(replies), []

        def send(session, body):
            sent.append(json.loads(json.dumps(body)))
            step = next(script)
            return (None, step) if isinstance(step, str) else (step, None)
        monkeypatch.setattr(agent, "send", send)
        return agent.answer(None, question, pause=0), sent
    return run


TASK = {"question": "?", "answer": 37000, "must_call": ["calculate"],
        "must_read": ["loan_01.txt", "loan_04.txt"], "must_not_call": []}
READ_BOTH = reply(call("read_document", name="loan_01.txt"), call("read_document", name="loan_04.txt"))
ADD = reply(call("calculate", expression="25000 + 12000"))


def test_a_good_run_passes_and_the_model_sees_each_result(play):
    record, sent = play(READ_BOTH, ADD, reply(text="The total is $37,000."))
    assert agent.check(record, TASK) == []
    assert "Amelia Hartwell" in sent[1]["messages"][3]["content"]
    assert sent[2]["messages"][-1]["content"] == "37000"


@pytest.mark.parametrize("replies, problem", [
    ([READ_BOTH, reply(text="37,000")], "never used calculate"),
    ([reply(call("read_document", name="loan_01.txt")), ADD, reply(text="37000")], "never read loan_04.txt"),
    ([READ_BOTH, ADD, reply(text="$137,000")], "wrong answer: wanted 37000"),
    ([READ_BOTH, ADD, ADD, reply(text="37000")], "made the same call twice"),
    ([READ_BOTH, ADD, reply(call("send_money", to="me")), reply(text="37000")], "made up a tool: send_money"),
])
def test_a_bad_run_is_caught(play, replies, problem):
    record, _ = play(*replies)
    assert agent.check(record, TASK) == [problem]


def test_a_tool_that_was_not_needed_is_caught(play):
    record, _ = play(READ_BOTH, ADD, reply(text="37000"))
    assert agent.check(record, {**TASK, "must_not_call": ["read_document"]}) == \
        ["used read_document, which was not needed"]


def test_a_failed_call_does_not_count_as_using_the_tool(play):
    record, _ = play(READ_BOTH, reply(call("calculate", expression="lots")), reply(text="37000"))
    assert agent.check(record, TASK) == ["never used calculate"]


def test_an_agent_that_never_stops_is_stopped(play):
    record, sent = play(*[ADD] * 50)
    assert len(sent) == agent.MAX_STEPS
    assert agent.check(record, TASK) == [f"no answer after {agent.MAX_STEPS} steps"]


def test_a_reply_that_was_cut_short_is_not_an_answer(play):
    record, _ = play(reply(text="37000", reason="length"))
    assert record["status"] == "no_answer"


def test_a_busy_model_is_asked_once_more(play):
    assert play("429: busy", reply(text="hi"))[0]["requests"] == 2
    assert play("429: busy", "429: busy")[0]["status"] == "api_error"


@pytest.mark.parametrize("name", ["../../.env", "/etc/hosts", "../../labels/labels.json", "loan_99.txt"])
def test_only_loan_documents_can_be_read(name):
    result, problem = agent.use_tool("read_document", json.dumps({"name": name}))
    assert problem and result == f"Error: there is no document called {name}"


@pytest.mark.parametrize("arguments", ["not json", "[]", "{}", '{"name": 1}', '{"name": "loan_01.txt", "x": 1}'])
def test_bad_arguments_are_reported_to_the_model(arguments):
    assert agent.use_tool("read_document", arguments)[0].startswith("Error: ")


def test_personal_numbers_never_reach_the_model(monkeypatch, tmp_path):
    (tmp_path / "loan_x.txt").write_text("Card 4111 1111 1111 1111", encoding="utf-8")
    monkeypatch.setattr(agent, "DOCUMENTS", tmp_path)
    assert "4111" not in agent.use_tool("read_document", '{"name": "loan_x.txt"}')[0]


@pytest.mark.parametrize("expression, result", [
    ("2400 * 0.15", "360.0"), ("(1 + 2) * -3", "-9"), ("489.15 * 60", "29349.0")])
def test_calculate(expression, result):
    assert agent.calculate(expression) == result


@pytest.mark.parametrize("expression", ["__import__('os')", "9**9**9", "1/0", "2 +", "'a' * 9", "1" * 300])
def test_calculate_refuses_anything_but_simple_sums(expression):
    with pytest.raises(ValueError):
        agent.calculate(expression)


def test_tasks_use_real_tools_and_documents():
    documents = {name.split("#")[0] for name in load_passages()}
    for task in json.loads(agent.TASKS.read_text(encoding="utf-8")):
        assert set(task["must_call"] + task["must_not_call"]) <= set(agent.TOOLS)
        assert set(task["must_read"]) <= documents
