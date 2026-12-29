# Roadmap: document extraction evaluator

Test an LLM that extracts six fields from loan agreements: score it, guard it in
CI, attack it, and report the risk. Work happens one step at a time, and a step is
finished only when its "done when" is met and its question can be answered
without notes.

## How each step is approved

1. Build the step and leave it uncommitted.
2. Walk through what changed and why.
3. Commit and push only after the owner understands it and approves.

**Status:** step 1 is done and CI is green. Step 2 is built and pushed.
Step 3 has an AI-drafted answer key waiting for hand review. The restructure below
is still to do.

## Steps

| Step | Build | Done when | Question to answer |
|---|---|---|---|
| 1 | Folders, field list, offline tests in CI | CI is green on GitHub | Why should CI not depend on a live model yet? |
| 2 | About 20 synthetic loan documents, some messy | Each has a note on what makes it tricky | Which real-world failure does each document represent? |
| 3 | Answer key, drafted by AI and corrected by hand | Every document is reviewed by hand and a sample rechecked a day later | What can go wrong when AI drafts the labels, and how does the review guard against it? |
| 4 | Extraction script: strict JSON, schema check, prompt version, latency and token use per run | One command produces output for all documents | Why is malformed output a separate failure from a wrong value? |
| 5 | Precision and recall per field, run several times to see variation | There is a baseline, and the worst field is explained | When does a made-up value hurt precision but not recall? |
| 6 | Results in Postgres, checked with SQL | SQL and Python totals agree | What can SQL catch that the scorer cannot? |
| 7 | CI gate against the baseline | A deliberately worse prompt fails the build | How was the margin chosen? |
| 8 | Promptfoo comparison of prompts or models | The winner is known, by field and by how much | Is the difference bigger than run-to-run variation? |
| 9 | DeepEval judge for clause summaries, checked against about 20 human scores | Agreement rate is known, with one judge mistake | Why trust this judge? |
| 10 | Security: prompt injection, tenant isolation, personal data | Table of attacks tried, blocked and missed | Which attack got through, and why? |
| 11 | Tracing with Langfuse | One failure is traced from score to exact model call | What does tracing show that a score does not? |
| 12 | Test plan and release recommendation | Someone else could decide from the page | What risk remains? |
| 13 | README, resume bullet, two-minute walkthrough | It can be explained without notes | Why this metric, threshold and tool? |

Optional, once the steps above are solid: a FastAPI service with Postman tests,
retrieval scored with RAGAS, or a small agent with tool-call checks.
CTF practice runs alongside.

## Model choice

- Claude API, called through the official Python SDK, replaces OpenRouter. It is billed separately from a Claude Pro plan.
- Start with Claude Haiku 5.5 (`claude-haiku-5-5`), the low-cost model.
- Compare it with Claude Sonnet 5.6 (`claude-sonnet-5-6`) in step 8. Keep the cheaper one unless the scores show a real gain.
- The key lives in `.env` as `ANTHROPIC_API_KEY`, never in the repo. Needed from step 4.

## Changes from the original plan

- Latency, token use and repeated runs added to steps 4 and 5.
- OpenRouter replaced by the Claude API (see Model choice).
- Tracing added as step 11.
- Agent evaluation added as an option.
- Security moved ahead of the API service and RAGAS.

## Restructure (planned, not done yet)

The original suite tests AI-generated code, a different task from this plan. It
will be removed from this branch as a separate change, after step 1 is approved.
The original version stays on `main` until this branch is merged, and in Git
history after that.

| Now | Change |
|---|---|
| `tests/test_ai_generator.py` | Remove |
| `prompts.json`, `positivePrompts.json`, `NegativePrompts.json`, `ExpectationPrompts.json` | Remove |
| `utils/api_client.py` (OpenRouter) | Remove; a Claude client is written in `src/` in step 4 |
| `README.md` | Rewrite for the loan document evaluator |
| `requirements.txt` | Drop unused packages; the Claude SDK is added in step 4 |
| `.github/workflows/ping.yml` | Removed in step 2: no longer needed, and failing |

Ideas worth reusing: calling the model once per session, and keeping prompts in
files.

## Lessons from the original suite

Known problems, each reproduced:

- With no API key, 2 of its 3 tests still pass, because empty output is not rejected.
- A correct recursive factorial fails: `exec` is given separate globals and locals.
- An `is_even` that always returns `True` passes.
- Prompts with no matching check pass without testing anything.
- The restricted `exec` is not a sandbox: generated code can still reach Python's loaded classes.
- The README lists seven tests. Three functions exist; prompt leakage, toxic content and hallucination are not implemented.
- `api_client.py` sets `model` twice, so the second silently wins and the README names the wrong model.

## Rules

- Never publish a number that was not measured.
- AI may write code and draft labels. A label counts only after a person has checked it.
- Log what broke and what it taught.
