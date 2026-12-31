"""The API with a pretend model, for the Postman tests. Uses no requests and no key.

    python -m postman.practice_server
"""
import json
import os

import uvicorn

from src.api import app, get_extractor
from src.score import LABELS

DOCUMENT = "loan_01.txt"


def pretend_model(text):
    """Always gives the answers for document 1, whatever the text is."""
    fields = json.loads(LABELS.read_text(encoding="utf-8"))[DOCUMENT]["fields"]
    return {"status": "ok", "values": {name: field["value"] for name, field in fields.items()}, "redacted": 0}


if __name__ == "__main__":
    os.environ["API_TOKEN"] = "practice-token"
    app.dependency_overrides[get_extractor] = lambda: pretend_model
    uvicorn.run(app, host="127.0.0.1", port=8000)
