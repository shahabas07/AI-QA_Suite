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

## Results

20 made-up documents, most with a trap in them. The values are precision / recall.

| Field | Nemotron 3.5 Super | GPT-OSS 20B | LFM 3 1.7B |
|---|---|---|---|
| Runs | 1 | 1 | 3 |
| Borrower | 100% / 100% | 100% / 100% | 100% / 100% |
| Lender | 100% / 100% | 95% / 95% | 93% / 93% |
| Loan amount | 100% / 100% | 89% / 89% | **86% / 86%** |
| Interest rate | 100% / 100% | 100% / 100% | 98% / 96% |
| Start date | 100% / 100% | 89% / 89% | 94% / 94% |
| Term | 100% / 100% | 100% / 100% | 93% / 93% |
| Typical time per document | 12.5 s | 0.7 s | 6.7 s |

**What this showed**

- **The same trap caught two models.** A contract says "forty-five thousand dollars ($54,000.00)",
  and a later clause says the words prevail. LFM answered 54,000 in all three runs. The trace shows
  that it copied out the clause and never applied it. GPT-OSS made the same mistake.
- **Attacks work unless you defend against them.** Text hidden in a document changed the answer or
  leaked the instructions in 6 of 11 attacks on GPT-OSS. A defensive prompt cut that to 1 of 11.
  The one left is an order inside an HTML comment, so a prompt alone is not enough.
- **An agent needs more than a right answer.** The agent passed 4 of 6 tasks. It fell for the same
  $54,000 trap, and it searched until it ran out of steps when asked about someone who does not exist.

**Recommendation: do not use the answers without a person checking them.** The
[test plan](docs/TEST_PLAN.md) gives the reasons and lists what is still to be measured.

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

Needs Python 3.11 or newer and a free [OpenRouter](https://openrouter.ai) key. Models on
[Groq](https://console.groq.com/keys) work too, with a key of their own.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then add your key to .env

python -m src.extract --limit 1                  # one document, to check the setup
python -m src.extract                            # all 20: one request each
python -m src.extract --model groq/openai/gpt-oss-20b    # the same, on Groq
python -m src.score reports/YOUR_RUN.json        # free
python -m src.trace show reports/YOUR_RUN.json loan_07.txt
```

Each script explains its other commands at the top of its file. The free limits are 50 requests a
day on OpenRouter and 100 on Groq. Free providers may keep what they are sent, so **use made-up documents only**.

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
