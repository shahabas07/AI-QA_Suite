"""Milestone 1: prove the project is wired up. No API key or network needed."""
import subprocess
from pathlib import Path

import pytest

from src.fields import LOAN_FIELDS

ROOT = Path(__file__).resolve().parent.parent


def test_scope_is_the_six_agreed_fields():
    assert set(LOAN_FIELDS) == {
        "borrower_name", "lender", "loan_amount",
        "interest_rate", "start_date", "term",
    }
    assert len(LOAN_FIELDS) == 6  # a set would hide duplicates


@pytest.mark.parametrize("folder", ["data", "labels", "src", "tests", "reports"])
def test_project_folder_exists(folder):
    assert (ROOT / folder).is_dir()


def test_env_file_is_ignored_by_git():
    result = subprocess.run(["git", "check-ignore", "-q", ".env"], cwd=ROOT)
    assert result.returncode == 0, ".env is not ignored: API keys could be committed"
