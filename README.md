<div align="center">

<img src="docs/images/banner.svg" alt="A contract says forty-five thousand dollars in words and $54,000 in figures, and a clause says the words count. The AI answered 54,000. The right answer is 45,000." width="100%">

# AI QA Suite

**An AI that reads contracts always gives an answer. This project finds out when that answer is wrong.**

<a href="https://github.com/shahabas07/AI-QA_Suite/actions/workflows/tests.yml"><img alt="Tests" src="https://img.shields.io/github/actions/workflow/status/shahabas07/AI-QA_Suite/tests.yml?branch=main&style=for-the-badge&label=tests&logo=githubactions&logoColor=white"></a>
<img alt="automated tests: 200+" src="https://img.shields.io/badge/automated_tests-200%2B-16a34a?style=for-the-badge&logo=pytest&logoColor=white">
<img alt="models tested: 3" src="https://img.shields.io/badge/models_tested-3-7c3aed?style=for-the-badge">
<img alt="attacks: 11" src="https://img.shields.io/badge/attacks-11-e11d48?style=for-the-badge">
<img alt="Python: 3.11+" src="https://img.shields.io/badge/Python-3.11%2B-3776AB?style=for-the-badge&logo=python&logoColor=white">
<img alt="PostgreSQL: 17" src="https://img.shields.io/badge/PostgreSQL-17-4169E1?style=for-the-badge&logo=postgresql&logoColor=white">

[📊 Results](#-results) · [🏗️ Architecture](#architecture) · [✅ Live checks](https://github.com/shahabas07/AI-QA_Suite/actions) · [📋 Test plan](docs/TEST_PLAN.md) · [🎤 Two-minute walkthrough](docs/WALKTHROUGH.md)

</div>

Three AI models read 20 tricky loan agreements. Every answer is scored against a reviewed key, any mistake can be
traced to the exact call, and one model is attacked with orders hidden inside documents.

## ⚡ At a glance

| | |
|---|---|
| 🤖 **3 models compared** | From 0 to 7 mistakes in 120 values, scored field by field |
| 🪤 **1 trap that caught 2 models** | A contract states two amounts, $9,000 apart, and a clause says which one counts. Both models gave the wrong one |
| 🛡️ **6 → 1 successful attacks** | Out of 11 hidden in documents, after adding a defensive prompt |
| 🧪 **200+ automated tests** | Run on every push, with no API key and no cost |
| ⚖️ **2 independent scorers** | Python and SQL agree on every count |
| 🚦 **1 clear recommendation** | Do not use the answers without a person checking them. [Here is why](docs/TEST_PLAN.md) |

## ✅ See the verification results

You don't have to install anything. The automated checks are recorded in
**[GitHub Actions](https://github.com/shahabas07/AI-QA_Suite/actions)**:

| Workflow | What it shows | When it runs |
|---|---|---|
| **Tests**, job `offline-tests` | Every automated test by name, including the SQL checks on a real Postgres | Every push |
| **Tests**, job `search-tests` | The document search and its RAGAS scores | Every push |
| **Quality gate** | A live model run on all 20 documents, its scores and mistakes, and pass or fail against the baseline | When a pull request changes something that can affect the answers, or by hand |

Open a run, then a job, to read its log (GitHub asks you to sign in for that). Each quality gate run also keeps the
model's raw answers as a download called `new-run`. The model comparison, attack and agent results were measured
separately and are listed under [Results](#-results).

## 🔍 The mistake that explains the project

One test contract contains these two lines, far apart:

> **1. Principal.** The Lender will lend the Borrower forty-five thousand dollars ($54,000.00).
>
> **8. Interpretation.** Where an amount is stated in both words and figures and the two differ, the words prevail.

The right answer is **45,000**. LFM answered 54,000 in all three runs, and GPT-OSS made the same mistake.
The answer was in perfect format, so nothing warned the reader. Tracing the call showed that LFM had
copied out clause 8 and then not applied it.

That is why this project scores values against a reviewed answer key and does not stop at "the reply was valid JSON".

## Architecture

```mermaid
flowchart TB
    subgraph IN["1. Inputs"]
        direction LR
        DOCS["20 loan documents<br/>most with a trap"]
        PROMPT["Versioned prompts"]
        ATT["11 attack documents"]
    end

    subgraph RUN["2. Extraction"]
        direction LR
        RED["Remove personal<br/>numbers"] --> LLM["AI model<br/>OpenRouter or Groq"] --> VAL["Check the format:<br/>six typed fields"]
    end

    REP[("Saved run<br/>answers, time, tokens")]
    KEY["Answer key<br/>reviewed by a person"]

    subgraph EVAL["3. Evaluation"]
        direction LR
        SCORE["Score<br/>precision and recall"]
        SQL["Score again in SQL<br/>Postgres"]
        SEC["Attack report"]
        TRACE["Trace a mistake"]
    end

    subgraph DEC["4. Decision"]
        direction LR
        GATE{"Quality gate"}
        CMP["Compare models"]
        PLAN["Test plan and<br/>recommendation"]
    end

    DOCS --> RED
    ATT --> RED
    PROMPT --> LLM
    VAL --> REP
    REP --> SCORE & SQL & SEC & TRACE
    KEY --> SCORE & SQL
    SCORE --> GATE & CMP
    CMP --> PLAN
    SEC --> PLAN

    classDef input fill:#dbeafe,stroke:#2563eb,color:#0f172a
    classDef run fill:#ede9fe,stroke:#7c3aed,color:#0f172a
    classDef store fill:#fef3c7,stroke:#d97706,color:#0f172a
    classDef check fill:#dcfce7,stroke:#16a34a,color:#0f172a
    classDef decide fill:#ffe4e6,stroke:#e11d48,color:#0f172a
    class DOCS,PROMPT,ATT,KEY input
    class RED,LLM,VAL run
    class REP store
    class SCORE,SQL,SEC,TRACE check
    class GATE,CMP,PLAN decide
```

**How a change to the prompt is checked**

```mermaid
flowchart LR
    PR["Pull request<br/>changes the prompt"] --> T["Offline tests"]
    PR --> L["Live run on<br/>all 20 documents"]
    L --> G{"Clearly more mistakes<br/>than the baseline?"}
    G -- no --> OK["Build passes"]
    G -- yes --> NO["Build fails and<br/>names the field"]

    classDef step fill:#dbeafe,stroke:#2563eb,color:#0f172a
    classDef good fill:#dcfce7,stroke:#16a34a,color:#0f172a
    classDef bad fill:#ffe4e6,stroke:#e11d48,color:#0f172a
    class PR,T,L,G step
    class OK good
    class NO bad
```

## 📊 Results

20 made-up documents, six fields each. The values are precision / recall: how many of the values it gave
were right, and how many of the values it should have given it found.

| Field | Nemotron 3.5 Super | GPT-OSS 20B | LFM 3 1.7B |
|---|---|---|---|
| Full runs | 1 | 1 | 3 |
| Borrower | 100% / 100% | 100% / 100% | 100% / 100% |
| Lender | 100% / 100% | 95% / 95% | 93% / 93% |
| **Loan amount** | 100% / 100% | **89% / 89%** | **86% / 86%** |
| Interest rate | 100% / 100% | 100% / 100% | 98% / 96% |
| Start date | 100% / 100% | 89% / 89% | 94% / 94% |
| Term | 100% / 100% | 100% / 100% | 93% / 93% |
| Mistakes per run, of 120 values | 0 | 5 | 7 |
| Typical time per document | 12.5 s | 0.7 s | 6.7 s |

No winner is named yet: that needs three runs of every model, and two of them have one.

**What the tests found**

- **An average hides the problem.** LFM never got a borrower wrong, yet 14% of the loan amounts it gave were wrong.
- **The same total is not the same result.** LFM made exactly 7 mistakes in each run, but not the same 7.
- **A prompt alone does not stop attacks.** With the normal prompt, 6 of 11 attacks on GPT-OSS got through. With the
  defensive one, 1 still did: an order hidden in an HTML comment. It also had a cost: 2 of 20 normal replies broke the format.
- **An agent needs more than a right answer.** The agent passed 4 of 6 tasks. It fell for the $54,000 trap, and it kept
  searching until it ran out of steps when asked about a borrower who does not exist.
- **Search has to be tested on its own.** It found the right passage for 10 of 14 questions. An AI cannot answer
  from a passage it was never given.

## 🧰 What I built

| Question | How it is answered | Code |
|---|---|---|
| Is the answer right? | Precision and recall per field, against a reviewed answer key | [score.py](src/score.py), [labels/](labels/) |
| Is the scorer right? | The same rules written again in SQL must give the same result | [database.py](src/database.py), [sql/](sql/) |
| Did a change make it worse? | A CI gate compares a new run with three baseline runs | [gate.py](src/gate.py), [workflow](.github/workflows/quality-gate.yml) |
| Which model is better? | Side-by-side comparison that allows for run-to-run variation | [compare.py](src/compare.py), [promptfoo/](promptfoo/) |
| Can a document manipulate it? | 11 prompt-injection attacks and one clean control | [security.py](src/security.py), [data/attacks/](data/attacks/) |
| Does private data leak? | Personal numbers are removed before sending; database rows are separated by customer | [redact.py](src/redact.py), [tenants.sql](sql/tenants.sql) |
| Why did it fail? | A trace from the score back to the exact call, prompt and reasoning | [trace.py](src/trace.py) |
| Can an AI judge be trusted? | Its marks are compared with a person's, built with DeepEval | [judge.py](src/judge.py) |
| Does search find the right text? | Context recall and precision, with RAGAS | [search.py](src/search.py) |
| Does an agent use its tools properly? | The tool calls are checked as well as the answer | [agent.py](src/agent.py) |
| Can other programs use it? | FastAPI service with Postman tests; every reply says a person must review it | [api.py](src/api.py), [postman/](postman/) |

**Built with:** Python, pytest, PostgreSQL, GitHub Actions, DeepEval, RAGAS, Promptfoo, Langfuse, FastAPI, Postman, OpenRouter, Groq.

## 🧠 Design choices

- **The documents are difficult on purpose.** Conflicting amounts, missing rates, scan noise and replaced terms each stand
  for a [real failure](data/README.md). Easy documents give a perfect score that teaches nothing.
- **Wrong, missed and made-up values are counted separately**, because each needs a different fix.
- **The everyday tests never call a live model.** They stay fast, free and repeatable. Live runs happen only when a change
  could affect the answers.
- **The gate allows a small margin.** The same model varies between runs, so a gate with no margin would fail at random.
- **The release conditions were written before the remaining results**, so that the results cannot influence them.

## 🚀 Run it

Needs Python 3.11 or newer and a free [OpenRouter](https://openrouter.ai) key. A free
[Groq](https://console.groq.com/keys) key is needed only for models that start with `groq/` and for the AI judge.

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # then add your keys to .env

python -m src.extract --limit 1                          # one document, to check the setup
python -m src.extract                                    # all 20: one request each
python -m src.extract --model groq/openai/gpt-oss-20b    # the same, on Groq
python -m src.score reports/YOUR_RUN.json                # free
python -m src.trace show reports/YOUR_RUN.json loan_07.txt
```

Each script explains its other commands at the top of its file. The free limits are 50 requests a day on
OpenRouter and 100 on Groq. Free providers may keep what they are sent, so **use made-up documents only**.

**Tests** need no API key:

```bash
pip install -r requirements-judge.txt -r requirements-api.txt
pytest
```

The database tests are skipped unless `TEST_DATABASE_URL` points to a Postgres. GitHub Actions runs everything on each push.

## ⚠️ Limits, and what is still to be measured

- The documents are made up, short, and only 20. The results show which kinds of mistake to expect, not how a model would do on
  real loan documents.
- AI wrote the documents and drafted the answer key, which a person then reviewed.
- Still to do: two more runs of Nemotron and GPT-OSS, the gate failing on a deliberately worse prompt in CI, and the AI judge
  against a person's marks.

## 📚 Read more

- [Test plan and release recommendation](docs/TEST_PLAN.md): the risks, the evidence and the decision
- [Two-minute walkthrough](docs/WALKTHROUGH.md): the project explained in plain words
- [Roadmap](docs/ROADMAP.md): how it was built, step by step. It began as a test suite for AI-generated code, which is still in the Git history.
