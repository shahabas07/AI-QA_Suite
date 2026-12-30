# Roadmap: document extraction evaluator

Test an LLM that extracts six fields from loan agreements: score it, guard it in
CI, attack it, and report the risk. Work happens one step at a time, and a step is
finished only when its "done when" is met and its question can be answered
without notes.

## How each step is approved

1. Build the step and leave it uncommitted.
2. Walk through what changed and why.
3. Commit and push only after the owner understands it and approves.

**Status:** step 1 is done and CI is green. Step 2 is built and merged.
Step 3 has an AI-drafted answer key that the owner has reviewed by hand; a sample
is still to be rechecked a day later. Step 4 is built
and has produced output for all 20 documents. Step 5 has a tested scorer and one
run each of two models; it needs more runs before a baseline is saved. Step 6 is
built: SQL and Python agree on those two runs. Step 7's gate is built and tested on
simulated runs; it needs the baseline and one real failure. Step 8 can compare
saved runs, but naming a winner needs three runs of each model. Step 9's
judge is built, but the summaries, the hand scores and the judge's marks are still to
come. Step 10's defences are built
and tested; the attacks still have to be run against the model. Step 11 can trace
a failure in the terminal; sending to a real Langfuse project is still to be tried.
The restructure below is still to do.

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

- Free models on OpenRouter, because the project has no API budget. The Claude API needs paid credits, which a Claude Pro plan does not include.
- Start with NVIDIA Nemotron 3.5 Super (`nvidia/nemotron-3.5-super-vl:free`). It supports strict JSON and answered when three other free models, GLM-5.3 included, were too busy.
- Also score a much smaller model, LFM 3 1.7B (`liquid/lfm-3-1.7b:free`), because Nemotron made no mistakes in its first scored run and a perfect score leaves nothing to improve.
- Compare the two in step 8.
- Free use is limited to 50 requests a day, so two full runs of 20 documents. Plan repeated runs over several days.
- Free models can change or disappear. Every run records the model and provider that answered.
- Free providers may keep what they are sent. Only made-up documents may be used.
- The key lives in `.env` as `OPENROUTER_API_KEY`, never in the repo. Needed from step 4.

## Changes from the original plan

- Latency, token use and repeated runs added to steps 4 and 5.
- OpenRouter kept, with a stricter client (see Model choice).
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
| `utils/api_client.py` (OpenRouter) | Remove; replaced by `src/extract.py` in step 4 |
| `README.md` | Rewrite for the loan document evaluator |
| `requirements.txt` | Drop unused packages |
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
