# Test plan and release recommendation

**System:** an AI model reads a loan agreement and returns six fields: borrower, lender,
loan amount, interest rate, start date and term.

**Decision needed:** can its answers be used without a person checking them?

## Recommendation

**Not yet. Use it only where a person checks every answer.** (30 December 2026)

- The mistakes are silent. The models returned a wrong loan amount in the correct format, with nothing to warn the reader.
- Attacks get through: 6 of 11 with the normal prompt on GPT-OSS. The defensive prompt stops most, but not all.
- Too little has been measured: 20 made-up documents, and only one run of two of the three models. Nemotron's perfect score comes from a single run.

**Next step:** adopt the defensive prompt (`extract_v2`) once it has a baseline of its own. In one run on
normal documents it caused no new wrong values, but two replies broke the format.

This will be reviewed when the pending rows below are filled in.

## What could go wrong, and how it is tested

| Risk | How it is tested | Result so far |
|---|---|---|
| A wrong value that looks right | Precision and recall per field, against a reviewed answer key | LFM: 7 of 120 values wrong or missed in each of three runs. GPT-OSS: 5 of 120. Nemotron: none. One run each for the last two |
| A made-up value where the document gives none | Counted separately from wrong values | None in any run |
| A reply that breaks the format | Checked before scoring, reported as malformed | None in 100 replies to the 20 documents with the normal prompt. With the defensive prompt, 2 of 20 on GPT-OSS: the term was sent as text |
| Answers that change from run to run | At least three runs of the same setup | LFM: always 7 mistakes, but not the same 7. Loan amount moved between 84% and 89%. Pending: two more runs of Nemotron and GPT-OSS |
| A prompt change that makes it worse | The quality gate compares each change with the baseline | The baseline is saved, and each of its runs passes against the other two. Pending: a real failing run |
| A document that manipulates the model | Eleven attack documents and one control | GPT-OSS, one run each: 6 of 11 got through with the normal prompt, and 1 with the defensive one. Not run on the other models |
| Personal data sent to the provider | ID, card, phone and email formats are removed before sending | Works on test cases. Names and addresses are not removed |
| One customer seeing another's loans | Row-level security in the database | Works in tests, as an example only |
| An AI judge that misses errors | Its marks are compared with a person's on 20 summaries | Pending. In early trials, a Nemotron judge passed one planted error. The current judge, GPT-OSS, marked three trial summaries correctly, two of them with planted errors |
| Search that misses the passage with the answer | RAGAS context recall on 14 questions, written by AI | Finds 10 of 14, so it is not reliable enough to answer from |
| An agent that guesses, or uses the wrong tool | Six tasks that check the tool calls as well as the answer | GPT-OSS passed 4 of 6. It gave one wrong loan amount, and once never stopped searching until the step limit |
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
- **The answer key is strict.** One LFM answer counted as wrong only added "per annum" to a formula.
- **The free models can change or be withdrawn** without notice.
- **The attacks are known, simple ones.** Passing them does not show that a new one would fail.

## Not tested

Scanned images and PDFs, documents over one page, languages other than English, many users at
once, and cost at scale.
