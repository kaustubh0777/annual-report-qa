"""Real answers saved earlier, shown with a label when live answering is unavailable.

The file is written by `make samples`, never by hand.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

PATH = Path(__file__).with_name("samples.json")


@lru_cache
def load() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(PATH.read_text())
    return data


def _key(question: str) -> str:
    return " ".join(question.lower().split()).rstrip("?. ")


def find(question: str, reports: list[str] | None) -> dict[str, Any] | None:
    """Saved answers searched every report, so they only fit an unfiltered question."""
    if reports:
        return None
    for item in load()["answers"]:
        if _key(item["question"]) == _key(question):
            saved: dict[str, Any] = item
            return saved
    return None
