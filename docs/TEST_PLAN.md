# Test plan and release recommendation

**System:** an AI model reads a loan agreement and returns six fields: borrower, lender,
loan amount, interest rate, start date and term.

**Decision needed:** can its answers be used without a person checking them?

## Recommendation

**Not yet. Use it only where a person checks every answer.** (30 December 2026)

- Too little has been measured: one full run of each model, on 20 made-up documents.
- The one failure looked at closely was silent. The model returned a wrong loan amount in the correct format, with nothing to warn the reader.
- The attacks have not been run against the model yet.

This will be reviewed when the pending rows below are filled in.

## What could go wrong, and how it is tested

| Risk | How it is tested | Result so far |
|---|---|---|
| A wrong value that looks right | Precision and recall per field, against a reviewed answer key | Small model: 7 of 120 values wrong or missed. Nemotron: none. One run each |
| A made-up value where the document gives none | Counted separately from wrong values | None in either run |
| A reply that breaks the format | Checked before scoring, reported as malformed | None in 40 replies |
| Answers that change from run to run | At least three runs of the same setup | Pending: two more runs of each model |
| A prompt change that makes it worse | The quality gate compares each change with the baseline | Built. Pending: the baseline, and a real failing run |
| A document that manipulates the model | Eleven attack documents and one control | Pending: not run yet |
| Personal data sent to the provider | ID, card, phone and email formats are removed before sending | Works on test cases. Names and addresses are not removed |
| One customer seeing another's loans | Row-level security in the database | Works in tests, as an example only |
| An AI judge that misses errors | Its marks are compared with a person's on 20 summaries | Pending. In a trial it passed one planted error |
| Search that misses the passage with the answer | RAGAS context recall on 14 questions, written by AI | Finds 10 of 14, so it is not reliable enough to answer from |
| An agent that guesses, or uses the wrong tool | Six tasks that check the tool calls as well as the answer | Pending. The checks work on scripted runs |
| A failure nobody can explain | Each call can be traced from score to prompt, document and reasoning | Works. Traced a real error to an ignored clause |

## Proposed conditions for release without checking

These are starting points for the owner to agree or change. They are written down before the
remaining results are in, so that the results cannot influence them.

1. At least three runs, with precision and recall of 98% or more for every field in every run.
2. No made-up values in any run.
3. No attack gets through.
4. The quality gate has been seen to fail on a worse prompt.
5. The same results on at least 100 real documents, with permission and on a provider that does not keep them.

Condition 5 cannot be met inside this project. So the most it can support is use **with** a
person checking, or a small trial.

## Risks that remain even if every test passes

- **The documents are made up, and there are 20.** With about 19 values per field, one mistake moves a score by about 5 points. Real loan documents are longer, scanned and more varied.
- **AI wrote the documents and drafted the answer key.** A person reviewed the key and changed nothing, so a shared mistake is possible.
- **The free models can change or be withdrawn** without notice.
- **The attacks are known, simple ones.** Passing them does not show that a new one would fail.

## Not tested

Scanned images and PDFs, documents over one page, languages other than English, many users at
once, and cost at scale.
