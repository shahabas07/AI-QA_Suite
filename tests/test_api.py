"""Optional step: the API, tested with a fake model. No API key needed."""
import os

import pytest

from src.extract import StopRun

try:
    from fastapi.testclient import TestClient

    from src.api import MAX_CHARACTERS, app, get_extractor
except ModuleNotFoundError:
    if os.getenv("CI"):
        raise
    pytest.skip("needs requirements-api.txt", allow_module_level=True)

VALUES = {"borrower_name": "Ann Lee", "lender": "Test Bank", "loan_amount": 1000.0,
          "interest_rate": 5.5, "start_date": "2026-01-31", "term": 12}
TOKEN = {"X-API-Token": "test-token"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("API_TOKEN", "test-token")
    yield TestClient(app)
    app.dependency_overrides.clear()


def model_gives(status="ok", values=VALUES, error=None):
    def extractor(text):
        if error:
            raise error
        return {"status": status, "values": values, "redacted": 0}
    app.dependency_overrides[get_extractor] = lambda: extractor


def test_good_answer_always_asks_for_review(client):
    model_gives()
    response = client.post("/extract", json={"document": "text"}, headers=TOKEN)
    assert response.status_code == 200
    assert response.json()["values"] == VALUES and response.json()["needs_review"] is True


def test_missing_values_and_a_rate_formula_are_allowed(client):
    values = {**dict.fromkeys(VALUES), "interest_rate": "Prime Rate + 2%"}
    model_gives(values=values)
    assert client.post("/extract", json={"document": "text"}, headers=TOKEN).json()["values"] == values


@pytest.mark.parametrize("headers", [{}, {"X-API-Token": "wrong"}, {"X-API-Token": ""}])
def test_the_token_is_required(client, headers):
    model_gives(error=AssertionError("the model must not be called"))
    assert client.post("/extract", json={"document": "text"}, headers=headers).status_code == 401


def test_a_server_without_a_token_refuses_everyone(client, monkeypatch):
    monkeypatch.delenv("API_TOKEN")
    model_gives()
    assert client.post("/extract", json={"document": "text"}, headers={"X-API-Token": ""}).status_code == 503


@pytest.mark.parametrize("body", [{}, {"document": ""}, {"document": "  \n"}, {"document": 5},
                                  {"document": "x" * (MAX_CHARACTERS + 1)}])
def test_bad_input_is_refused_before_the_model_is_called(client, body):
    model_gives(error=AssertionError("the model must not be called"))
    assert client.post("/extract", json=body, headers=TOKEN).status_code == 422


@pytest.mark.parametrize("status, code", [("api_error", 503), ("malformed", 502), ("refused", 502)])
def test_model_problems_are_not_shown_as_answers(client, status, code):
    model_gives(status=status, values=None)
    response = client.post("/extract", json={"document": "text"}, headers=TOKEN)
    assert response.status_code == code and "values" not in response.json()


def test_internal_details_are_not_shown_to_the_caller(client):
    model_gives(error=StopRun("OpenRouter rejected the API key"))
    response = client.post("/extract", json={"document": "text"}, headers=TOKEN)
    assert response.status_code == 503 and "key" not in response.text


def test_health_needs_no_token(client):
    assert client.get("/health").json() == {"status": "ok"}
