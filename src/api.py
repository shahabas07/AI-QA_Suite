"""A small web API around the extractor, so that another program can use it.

    pip install -r requirements-api.txt
    uvicorn src.api:app                       then open http://127.0.0.1:8000/docs

    POST /extract   {"document": "text of the agreement"}   needs the header X-API-Token
    GET  /health    is it running?

Set API_TOKEN in .env to any long random text. Callers must send it, because each request
uses one of the 50 free model requests a day.

The reply always says "needs_review": true. The test plan recommends that a person checks
every answer, and a program that uses this API should not be able to miss that.
"""
import os
import secrets
from typing import Annotated

import requests
from dotenv import load_dotenv
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field, field_validator

from src.extract import MODEL, PROMPTS, ROOT, StopRun, extract

PROMPT = "extract_v1"
MAX_CHARACTERS = 50_000

load_dotenv(ROOT / ".env")
app = FastAPI(title="Loan document extractor")


class Document(BaseModel):
    document: str = Field(max_length=MAX_CHARACTERS)

    @field_validator("document")
    @classmethod
    def not_blank(cls, text):
        if not text.strip():
            raise ValueError("the document is empty")
        return text


class LoanTerms(BaseModel):
    borrower_name: str | None
    lender: str | None
    loan_amount: float | None
    interest_rate: float | str | None
    start_date: str | None
    term: int | None


class Answer(BaseModel):
    values: LoanTerms
    needs_review: bool = True
    model: str
    prompt: str
    personal_numbers_removed: int


def check_token(x_api_token: Annotated[str, Header()] = ""):
    expected = os.getenv("API_TOKEN")
    if not expected:
        raise HTTPException(503, "The server has no API_TOKEN set, so it accepts no requests.")
    if not secrets.compare_digest(x_api_token.encode(), expected.encode()):
        raise HTTPException(401, "Missing or wrong X-API-Token header.")


def get_extractor():
    """Return a function that reads one document. Tests replace this with a fake."""
    key = os.getenv("OPENROUTER_API_KEY")
    if not key:
        raise HTTPException(503, "The server has no model key set.")
    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {key}"
    prompt = (PROMPTS / f"{PROMPT}.txt").read_text(encoding="utf-8")
    return lambda text: extract(session, text, prompt)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/extract", dependencies=[Depends(check_token)])
def extract_document(body: Document, extractor=Depends(get_extractor)) -> Answer:
    try:
        record = extractor(body.document)
    except StopRun as problem:  # our key or limit, not the caller's fault
        print(f"Extraction stopped: {problem}", flush=True)
        raise HTTPException(503, "The model is not available right now.") from None
    if record["status"] == "api_error":
        raise HTTPException(503, "The model is busy. Try again shortly.")
    if record["status"] != "ok":
        raise HTTPException(502, f"The model gave no usable answer ({record['status']}).")
    return Answer(values=record["values"], model=MODEL, prompt=PROMPT,
                  personal_numbers_removed=record["redacted"])
