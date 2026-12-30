# AI QA Suite: loan document evaluator

An AI model reads loan agreements and returns six fields. This project measures **how often it
is right, where it fails and why**, and stops changes that make it worse.

```mermaid
graph LR
    D[20 loan documents] --> E[Extract]
    P[Prompt] --> E
    E --> R[Saved run]
    K[Reviewed answer key] --> S[Score]
    R --> S
    S --> G[Quality gate]
    S --> C[Compare models]
    S --> Q[Postgres]
    R --> T[Trace a mistake]
```

## Results so far

One run of each model on 20 made-up documents. The values are precision / recall.

| Field | Nemotron 3.5 Super | LFM 3 1.7B |
|---|---|---|
| Borrower | 100% / 100% | 100% / 100% |
| Lender | 100% / 100% | 95% / 95% |
| Loan amount | 100% / 100% | **84% / 84%** |
| Interest rate | 100% / 100% | 100% / 94% |
| Start date | 100% / 100% | 94% / 94% |
| Term | 100% / 100% | 95% / 95% |

One run is not enough to name a winner. More runs, the attack tests and the AI judge test are
still to come. The [test plan](docs/TEST_PLAN.md) lists what is measured and what is pending.

**One failure, traced:** a contract says "forty-five thousand dollars ($54,000.00)", and a later
clause says the words prevail. The small model quoted that clause in its reasoning, never applied
it, and answered 54,000.

## What is in it

| Part | Where |
|---|---|
| 20 documents, each with a note on what makes it tricky | [data/](data/) |
| Answer key: drafted by AI, reviewed by a person | [labels/](labels/) |
| Extraction with a strict JSON format | [src/extract.py](src/extract.py) |
| Precision and recall per field | [src/score.py](src/score.py) |
| Gate that fails the build when a prompt gets worse | [src/gate.py](src/gate.py) |
| Model comparison, also in Promptfoo | [src/compare.py](src/compare.py), [promptfoo/](promptfoo/) |
| Results in Postgres, with the scores checked again in SQL | [src/database.py](src/database.py), [sql/](sql/) |
| AI judge for summaries, checked against a person | [src/judge.py](src/judge.py) |
| Attacks, removal of personal numbers, tenant isolation | [src/security.py](src/security.py), [src/redact.py](src/redact.py) |
| Tracing from a score to the model call | [src/trace.py](src/trace.py) |
| Document search, scored with RAGAS | [src/search.py](src/search.py) |
| Agent with tools, checked on which tools it used | [src/agent.py](src/agent.py) |
| Web API with Postman tests | [src/api.py](src/api.py), [postman/](postman/) |

## Run it

Needs Python 3.11 or newer and a free [OpenRouter](https://openrouter.ai) key.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then add your key to .env

python -m src.extract --limit 1                  # one document, to check the setup
python -m src.extract                            # all 20: one request each
python -m src.score reports/YOUR_RUN.json        # free
python -m src.trace show reports/YOUR_RUN.json loan_07.txt
```

Each script explains its other commands at the top of its file. Free models allow 50 requests a
day. Free providers may keep what they are sent, so **use made-up documents only**.

## Tests

```bash
pip install -r requirements-judge.txt -r requirements-api.txt
pytest
```

They need no API key. The database tests are skipped unless `TEST_DATABASE_URL` points to a
Postgres. GitHub Actions runs everything on each push.

## Limits

The documents are made up, few and short. AI wrote them and drafted the answer key, which a
person then reviewed. The results say which kinds of mistake to expect, not how a model would do
on real loan documents.

The [roadmap](docs/ROADMAP.md) shows how it was built. The project began as a test suite for
AI-generated code, which is still in the Git history.
