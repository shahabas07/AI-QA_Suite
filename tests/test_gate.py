"""Milestone 7: the gate stops a worse run and lets normal variation through. No API key needed."""
import pytest

from src.gate import check_comparable, find_regressions


def summary(*runs, **changes):
    """Each run is a dict of {field: number of mistakes}."""
    mistakes = [{"run": number, "field": field} for number, run in enumerate(runs, 1)
                for field, amount in run.items() for _ in range(amount)]
    return {"runs": ["time"] * len(runs), "mistakes": mistakes, "model": "m", "effort": "e",
            "labels_sha256": "key", "unanswered": [[] for _ in runs], **changes}


# The worst runs have 3 loan_amount mistakes, 1 term mistake, and 4 mistakes in all.
BASELINE = summary({"loan_amount": 3, "term": 1}, {"loan_amount": 2}, {"loan_amount": 3})


@pytest.mark.parametrize("run", [
    {},                                                # perfect
    {"loan_amount": 3, "term": 1},                     # as bad as the worst baseline run
    {"loan_amount": 4},                                # one more in a field
    {"loan_amount": 4, "term": 2},                     # two more in all
])
def test_normal_variation_passes(run):
    assert find_regressions(summary(run), BASELINE) == []


@pytest.mark.parametrize("run, reason", [
    ({"loan_amount": 5}, "loan_amount"),               # two more in one field
    ({"start_date": 2}, "start_date"),                 # a field that was always right
    ({"loan_amount": 4, "term": 2, "lender": 1}, "all fields"),  # small slips that add up
])
def test_clearly_worse_run_fails(run, reason):
    [problem] = find_regressions(summary(run), BASELINE)
    assert problem.startswith(reason)


@pytest.mark.parametrize("new, baseline", [
    (summary({}), summary({}, {})),                    # too few baseline runs
    (summary({}), {**BASELINE, "labels_sha256": "old"}),
    (summary({}, model="other"), BASELINE),
    (summary({}, unanswered=[["loan_01.txt"]]), BASELINE),
])
def test_unfair_comparison_is_refused(new, baseline):
    with pytest.raises(ValueError):
        check_comparable(new, baseline, "key")


def test_a_different_prompt_may_be_compared():
    check_comparable(summary({}, prompt="new"), {**BASELINE, "prompt": "old"}, "key")
