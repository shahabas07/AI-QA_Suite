"""A small agent that answers questions about the loans, and checks on how it did it.

    python -m src.agent ask "What interest rate does Amelia Hartwell pay?"
    python -m src.agent test              run every task in data/agent_tasks.json

The model chooses which tools to use, and in what order. A right answer is not enough: it
could be a lucky guess. So the checks also look at the tool calls: were the needed tools
used, the right documents read, and nothing used that was not needed?

Each step is one free request, so one question can use up to MAX_STEPS requests (or more,
if a busy model has to be asked twice). All the tools only read; none can change anything.
"""
import argparse
import ast
import json
import operator
import os
import re
import sys
import time
from datetime import datetime

import requests
from dotenv import load_dotenv

from src.extract import (DOCUMENTS, EFFORT, MAX_TOKENS, MODEL, PROMPTS, REPORTS, RETRY_WAIT, ROOT,
                         SECONDS_BETWEEN_REQUESTS, StopRun, send)
from src.redact import redact
from src.search import Search, load_passages

TASKS = ROOT / "data" / "agent_tasks.json"
PROMPT = "agent_v1"
MAX_STEPS = 8
OPERATIONS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def search_documents(query):
    passages = load_passages()
    found = Search(passages).find(query)
    return "\n\n".join(f"[{name}]\n{passages[name]}" for name in found) or "No passage matches."


def read_document(name):
    # Compare with the real file names, so that a name like "../../.env" cannot leave the folder.
    if name not in {path.name for path in DOCUMENTS.glob("*.txt")}:
        raise ValueError(f"there is no document called {name}")
    return (DOCUMENTS / name).read_text(encoding="utf-8")


def calculate(expression):
    """Work out + - * / and brackets. Never uses eval, which could run any code."""
    def work_out(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in OPERATIONS:
            return OPERATIONS[type(node.op)](work_out(node.left), work_out(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -work_out(node.operand)
        raise ValueError("only numbers, + - * / and brackets are allowed")

    if len(expression) > 200:
        raise ValueError("the sum is too long")
    try:
        return str(round(work_out(ast.parse(expression.strip(), mode="eval").body), 2))
    except (SyntaxError, ArithmeticError) as error:
        raise ValueError(f"cannot work that out: {error}") from None


# Each tool: the function, what the model is told about it, and its one argument.
TOOLS = {
    "search_documents": (search_documents, "Find the passages that best match some words.", "query"),
    "read_document": (read_document, "Read one whole document, such as loan_01.txt.", "name"),
    "calculate": (calculate, "Work out a sum, such as (1200 + 300) * 0.05.", "expression"),
}
TOOL_LIST = [{"type": "function", "function": {
    "name": name, "description": about,
    "parameters": {"type": "object", "properties": {argument: {"type": "string"}},
                   "required": [argument], "additionalProperties": False}}}
    for name, (_, about, argument) in TOOLS.items()]


def use_tool(name, arguments):
    """Run one tool call. Returns (what to tell the model, the problem or None)."""
    try:
        if name not in TOOLS:
            raise ValueError(f"there is no tool called {name}")
        function, _, argument = TOOLS[name]
        values = json.loads(arguments)  # a JSONDecodeError is a ValueError too
        if not isinstance(values, dict) or set(values) != {argument} or not isinstance(values[argument], str):
            raise ValueError(f"{name} needs exactly one text argument, {argument}")
        return redact(function(values[argument]))[0], None
    except ValueError as problem:
        return f"Error: {problem}", str(problem)


def answer(session, question, model=MODEL, pause=SECONDS_BETWEEN_REQUESTS):
    """Let the model work on one question. Returns a record of every step.

    status: ok (it gave an answer, right or wrong), no_answer, or api_error (no reply arrived).
    """
    record = {"question": question, "status": "no_answer", "answer": None, "problem": None,
              "requests": 0, "calls": []}
    messages = [{"role": "system", "content": (PROMPTS / f"{PROMPT}.txt").read_text(encoding="utf-8")},
                {"role": "user", "content": question}]
    for _ in range(MAX_STEPS):
        body = {"model": model, "max_tokens": MAX_TOKENS, "temperature": 0, "reasoning": {"effort": EFFORT},
                "provider": {"require_parameters": True}, "messages": messages, "tools": TOOL_LIST}
        for wait in (pause, RETRY_WAIT):
            time.sleep(wait)
            record["requests"] += 1
            reply, problem = send(session, body)
            if reply:
                break
        else:
            return {**record, "status": "api_error", "problem": problem}
        choice = (reply.get("choices") or [{}])[0]
        message, reason = choice.get("message") or {}, choice.get("finish_reason")
        calls = message.get("tool_calls") or []
        if reason not in ("stop", "tool_calls"):  # cut short, so a tool call may be incomplete
            return {**record, "problem": f"no complete reply: {reason}"}
        if not calls:
            if not message.get("content"):
                return {**record, "problem": "the reply was empty"}
            return {**record, "status": "ok", "answer": message["content"].strip()}
        # Send back the model's own message, with its reasoning, so it can carry on from there.
        messages.append({key: message[key] for key in ("role", "content", "tool_calls", "reasoning_details")
                         if key in message})
        for call in calls:
            name, arguments = call["function"]["name"], call["function"]["arguments"]
            result, problem = use_tool(name, arguments)
            record["calls"].append({"tool": name, "arguments": arguments, "problem": problem, "result": result})
            messages.append({"role": "tool", "tool_call_id": call["id"], "content": result})
    return {**record, "problem": f"no answer after {MAX_STEPS} steps"}


def right_answer(given, expected):
    if isinstance(expected, str):
        return expected.lower() in given.lower()
    numbers = re.findall(r"\d+(?:\.\d+)?", given.replace(",", ""))
    return any(float(number) == expected for number in numbers)


def check(record, task):
    """Return everything wrong with how one task was done. An empty list means it passed."""
    if record["status"] != "ok":
        return [record["problem"]]
    problems = []
    if not right_answer(record["answer"], task["answer"]):
        problems.append(f"wrong answer: wanted {task['answer']}")
    worked = [call for call in record["calls"] if not call["problem"]]
    for tool in task["must_call"]:
        if tool not in {call["tool"] for call in worked}:
            problems.append(f"never used {tool}")
    read = {json.loads(call["arguments"])["name"] for call in worked if call["tool"] == "read_document"}
    problems += [f"never read {name}" for name in task["must_read"] if name not in read]
    used = [call["tool"] for call in record["calls"]]
    problems += [f"used {tool}, which was not needed" for tool in task["must_not_call"] if tool in used]
    problems += [f"made up a tool: {tool}" for tool in dict.fromkeys(used) if tool not in TOOLS]
    same = [(call["tool"], call["arguments"]) for call in record["calls"]]
    if len(set(same)) < len(same):
        problems.append("made the same call twice")
    return problems


def show(record):
    for call in record["calls"]:
        print(f"    {call['tool']} {call['arguments']}" + (f"  -> {call['problem']}" if call["problem"] else ""))
    print(f"    answer: {record['answer'] or record['problem']}")


def main():
    parser = argparse.ArgumentParser(description="Ask an agent about the loans, or test it.")
    parser.add_argument("--model", default=MODEL)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("ask").add_argument("question")
    commands.add_parser("test").add_argument("--limit", type=int, help="only the first N tasks")
    args = parser.parse_args()

    load_dotenv(ROOT / ".env")
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        sys.exit("No API key found. Add OPENROUTER_API_KEY=your-key to .env and save the file.")
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {key}"

    try:
        if args.command == "ask":
            record = answer(session, args.question, args.model)
            show(record)
            sys.exit(record["status"] != "ok")
        tasks = json.loads(TASKS.read_text(encoding="utf-8"))[:args.limit]
        REPORTS.mkdir(exist_ok=True)
        output = REPORTS / f"agent_{datetime.now():%Y%m%d_%H%M%S}.json"
        results = []
        for task in tasks:
            record = answer(session, task["question"], args.model)
            results.append({**record, "problems": check(record, task)})
            output.write_text(json.dumps({"model": args.model, "prompt": PROMPT, "results": results},
                                         indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            word = "NO REPLY" if record["status"] == "api_error" else "FAIL" if results[-1]["problems"] else "PASS"
            print(f"{word}  {task['question']}")
            show(record)
            for problem in results[-1]["problems"]:
                print(f"    problem: {problem}")
    except StopRun as problem:
        sys.exit(str(problem))
    tested = [r for r in results if r["status"] != "api_error"]
    passed = sum(not r["problems"] for r in tested)
    print(f"\n{passed} of {len(tested)} tasks passed, {len(results) - len(tested)} got no reply, "
          f"{sum(r['requests'] for r in results)} requests used\nSaved to {output}")
    sys.exit(passed != len(results))


if __name__ == "__main__":
    main()
