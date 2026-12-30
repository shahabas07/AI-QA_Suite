# Two-minute walkthrough

Practise this until you can say it in your own words.

## The talk

> Companies are starting to use AI to read documents such as loan agreements. The AI always gives
> an answer. The hard part is knowing when the answer is wrong. My project measures that.
>
> I have 20 made-up loan documents. Some are clean, and most hide a trap: a missing rate, a
> conflicting amount, a messy scan. I have a reviewed answer key. A script sends each document to a
> model, and a scorer compares the six fields it returns with the key.
>
> I report precision and recall for each field, not one overall score. Over three runs, a small
> model scored 86% on loan amount and 100% on borrower names. An average would have hidden that.
>
> Then I asked why. In one contract the words said forty-five thousand and the figures said 54,000,
> and a clause said the words count. The trace showed that the model copied out that clause and
> still used the figures. So it read the rule but did not apply it. A second model made the same
> mistake.
>
> I also attacked it, with orders hidden inside documents. Six of eleven attacks worked. A
> defensive prompt cut that to one, so a prompt helps but is not enough.
>
> Around that I built safeguards: a gate that fails the build if a prompt change makes results
> worse, a second scorer in SQL that must agree with the first, and a check on whether an AI judge
> can be trusted. In an early trial, one judge approved a summary with the wrong loan amount.
>
> My recommendation is not to use the answers without a person checking them, because 20 made-up
> documents are not enough evidence. Being able to say that, with reasons, is the point.

## Questions to be ready for

| Question | Short answer |
|---|---|
| Why does the main CI not call a live model? | It would be slow, use up a limited quota and fail at random. Live runs happen only when a prompt changes. |
| Why keep the documents tricky? | Easy documents give a perfect score that teaches nothing. |
| What can go wrong when AI drafts the labels? | A shared mistake looks like a correct answer. A person must decide the values independently. |
| Why is a malformed reply not the same as a wrong value? | Code can detect a broken format. A wrong value in the right format passes unnoticed. |
| When does precision fall but not recall? | When the model makes up a value that the document does not give. |
| What does SQL add? | It refuses duplicate or impossible data, and it makes patterns across runs easy to find. |
| How was the gate's margin chosen? | As a first guess, because the same model varies between runs. Then I checked it: each of the three baseline runs passes against the other two. |
| When is one model really better? | When all its runs beat all the other's, with at least three runs each. |
| Why trust an AI judge? | Only as far as it agrees with a person, especially on the bad examples. |
| How do you stop prompt injection? | Not with a prompt alone. Limit what the model can see and check its output in code. |
| What does a trace add to a score? | The score says what is wrong. The trace shows where it went wrong. |
| What risk remains? | Real documents: longer, scanned, more varied, and never tested here. |
