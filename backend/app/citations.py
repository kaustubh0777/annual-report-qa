"""Check each sentence against the passages it cites, before anyone sees it."""

import re
from collections.abc import Iterator
from dataclasses import dataclass

from app.search import Passage

_CITE = re.compile(r"\[(\d{1,2}(?:\s*,\s*\d{1,2})*)\]")
# Skips the digits inside names such as "10-K" or "H100".
_NUMBER = re.compile(r"(?<![\w.,])[$€£]?\(?(\d[\d,]*(?:\.\d+)?)(?![\d]|-?[A-Za-z])\)?")
_SCALE = re.compile(r"^[)\s]*(thousand|million|billion|trillion)\b", re.I)
_POWER = {"thousand": 3, "million": 6, "billion": 9, "trillion": 12}
_END = re.compile(r"[.!?][\"”)]?(?:\s*\[[\d,\s]+\])*(?=\s+\S)|\n+")


@dataclass(frozen=True)
class Checked:
    text: str
    citations: list[int]
    problem: str | None  # None means the sentence may be shown


class SentenceSplitter:
    """Cut a stream of text into sentences.

    A full stop only counts once the sentence has a citation, so 'U.S. sales' stays whole.
    """

    def __init__(self) -> None:
        self._buffer = ""

    def feed(self, text: str) -> Iterator[str]:
        self._buffer += text
        start = 0
        while match := _END.search(self._buffer, start):
            sentence = self._buffer[: match.end()]
            if "\n" not in match.group() and not _CITE.search(sentence):
                start = match.end()
                continue
            # A citation may still be arriving right after the full stop.
            if self._buffer[match.end() :].lstrip().startswith("[") and "\n" not in match.group():
                if not re.match(r"\s*\[[\d,\s]+\]", self._buffer[match.end() :]):
                    return
                start = match.end()
                continue
            self._buffer = self._buffer[match.end() :]
            start = 0
            if sentence.strip():
                yield sentence
        return

    def finish(self) -> str:
        rest, self._buffer = self._buffer, ""
        return rest


def cited_numbers(text: str) -> list[int]:
    found = [int(n) for group in _CITE.findall(text) for n in group.split(",")]
    return list(dict.fromkeys(found))


def _values(text: str) -> list[tuple[str, int]]:
    """Return (digits, power of ten) for every number in the text."""
    values = []
    for match in _NUMBER.finditer(text):
        scale = _SCALE.match(text[match.end() :])
        power = _POWER[scale.group(1).lower()] if scale else 0
        values.append((match.group(1).replace(",", "").rstrip("."), power))
    return values


def _supported(digits: str, power: int, source: set[str]) -> bool:
    if digits in source:
        return True
    # Tables print "478,834" under "in millions" while people write "$478.8 billion".
    decimals = len(digits.partition(".")[2])
    if not power:
        return any(float(digits) == float(s) for s in source)
    if len(digits.replace(".", "")) < 2:
        return False  # one digit after rounding would match almost anything
    for shift in (3, 6, 9):
        if any(round(float(s) / 10**shift, decimals) == float(digits) for s in source):
            return True
    return False


def check(sentence: str, passages: list[Passage], question: str = "") -> Checked:
    citations = cited_numbers(sentence)
    if not citations:
        return Checked(sentence, [], "no citation")
    if any(not 1 <= n <= len(passages) for n in citations):
        return Checked(sentence, citations, "unknown source")
    cited = [passages[n - 1] for n in citations]
    source = {d for p in cited for d, _ in _values(f"{p.title} {p.body}")}
    asked = {d for d, _ in _values(question)}
    for digits, power in _values(_CITE.sub("", sentence)):
        # Repeating a year from the question is fine. Repeating an amount from it is not.
        is_asked_year = digits in asked and re.fullmatch(r"(19|20)\d\d", digits) is not None
        if not is_asked_year and not _supported(digits, power, source):
            return Checked(sentence, citations, f"{digits} is not in the cited passage")
    return Checked(sentence, citations, None)
