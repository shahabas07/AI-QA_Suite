"""The fields we ask the model to extract from every loan agreement.

Labels, the extraction prompt and the scorer will all read this one list,
so they cannot drift apart.
"""

LOAN_FIELDS = (
    "borrower_name",
    "lender",
    "loan_amount",
    "interest_rate",
    "start_date",
    "term",
)
