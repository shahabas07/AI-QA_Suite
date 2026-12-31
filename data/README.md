# Loan documents

Twenty made-up loan agreements for testing the extractor. AI wrote them for this
project. Every person, company and loan is fictional.

The files have neutral names so that the name gives the model no hint. These notes
are for people and must never be sent to the model.

The notes say what makes each document tricky, not what the right answer is. The
answers are in `labels/`: drafted by AI, then reviewed by a person.

| Document | Type | What makes it tricky | Real-world failure it represents |
|---|---|---|---|
| `loan_01.txt` | Clean | Nothing. Every field is labelled and stated once. | Baseline: if this fails, the problem is the prompt or the code, not the document. |
| `loan_02.txt` | Clean | Short, with the values inside one sentence instead of a list. | A brief note is read less reliably than a full agreement. |
| `loan_03.txt` | Clean | The values sit in a text table. | Table borders and columns break extraction. |
| `loan_04.txt` | Zero or missing | A family letter with no headings. Interest is mentioned only to rule it out. | "No interest" is confused with "the rate was not given". |
| `loan_05.txt` | Missing value | The rate is in a schedule that is not attached. An unrelated percentage appears nearby. | The model fills a gap with a guess or the nearest number. |
| `loan_06.txt` | Missing value | The start date depends on a later event and its blank is empty. The signing date is present. | The wrong date is used because the right one is absent. |
| `loan_07.txt` | Conflict | The amount in words and the amount in figures disagree. A clause near the end says which one counts. | A typing error in a contract is passed on without being noticed. |
| `loan_08.txt` | Format | A date made only of numbers can be read in two orders. Other parts of the document settle it. | Day and month are swapped for documents from another country. |
| `loan_09.txt` | Distractors | Five percentages appear, and only one is the contract rate. | APR or a penalty rate is reported as the interest rate. |
| `loan_10.txt` | Distractors | Seven full dates appear. A sentence defines which event starts the loan. | The signing or application date is reported as the start date. |
| `loan_11.txt` | Scan noise | Letters and digits are swapped, as in a poor scan, and spacing is broken. | Scanned paperwork gives misread names and amounts. |
| `loan_12.txt` | Distractors | Cash received, loan amount and total repayable are all shown. | The net payout or the total is reported as the loan amount. |
| `loan_13.txt` | Distractors | Broker, servicer, guarantor and lender are all named, and the borrower is called something else. | The wrong company is recorded as lender or borrower. |
| `loan_14.txt` | Conflict | An amendment replaces some of the original terms and leaves the rest alone. | Out-of-date terms are reported after a contract changes. |
| `loan_15.txt` | Implied value | The term is never stated as a length. An unrelated period in months appears. | A value that must be worked out is skipped or replaced by a distractor. |
| `loan_16.txt` | Implied value | The rate is a formula, with an example figure and a minimum beside it. | An illustration is reported as the actual rate. |
| `loan_17.txt` | Format | Indian digit grouping and local wording. A fee looks similar to the amount. | Amounts are wrong by a factor of ten for other number formats. |
| `loan_18.txt` | Format | Old legal wording with every value written in words and no digits. | Values are missed when there are no numerals to find. |
| `loan_19.txt` | Conflict | An email thread, newest first. The final terms are spread over several messages. | An earlier offer is reported as the agreed terms. |
| `loan_20.txt` | Missing value | A blank template with example values in its instructions. | The model invents a loan from a form nobody filled in. |
