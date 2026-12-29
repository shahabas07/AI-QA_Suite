# Answer key

`labels.json` holds the correct six values for each document in `data/documents/`.

**How it was made:** AI wrote the first draft and a person corrects it. A document
counts as checked only when its `reviewed` is `true`. Do not publish scores measured
against documents that are still `false`.

## How to review a document

1. Read the document first and decide the six values before looking at the draft.
   Reading the draft first makes its mistakes easy to miss.
2. Compare with `labels.json`. Fix any wrong `value`, and its `quote` if needed.
3. Read the `note`, which explains any judgement call. Change it if you disagree.
4. Set `reviewed` to `true`.

## Rules for values

| Field | Rule | Example |
|---|---|---|
| `borrower_name`, `lender` | Full name as written, in normal case, without roles or addresses | `"Northfield Savings Bank"` |
| `loan_amount` | Number only, before fees, no currency | `25000` |
| `interest_rate` | Yearly percentage as a number. Text only if the rate is a formula | `6.5` |
| `start_date` | `YYYY-MM-DD` | `"2026-01-15"` |
| `term` | Whole months | `60` |
| Any field | `null` if the document does not give it. `0` interest only if it says there is none | `null` |

`quote` is copied from the document, to show where the value came from. For `null`,
it shows where the value should have been.
