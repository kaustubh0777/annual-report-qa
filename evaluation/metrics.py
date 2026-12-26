"""Pure scoring functions."""

from dataclasses import dataclass
from typing import Any

PageRef = tuple[str, int]  # (report id, PDF page)


@dataclass(frozen=True)
class Score:
    """One question under one setup. None means the metric does not apply to it."""

    hit: bool | None
    reciprocal_rank: float | None
    correct: bool | None
    citations_ok: int
    citations_total: int
    refusal_correct: bool


def is_hit(evidence: list[dict[str, Any]], pages: list[PageRef]) -> bool:
    """Every report the question needs must have an accepted page among the results."""
    return all(any((e["report"], p) in pages for p in e["pages"]) for e in evidence)


def reciprocal_rank(evidence: list[dict[str, Any]], pages: list[PageRef]) -> float:
    accepted = {(e["report"], p) for e in evidence for p in e["pages"]}
    return next((1 / rank for rank, page in enumerate(pages, 1) if page in accepted), 0.0)


def has_values(values: list[list[str]], text: str) -> bool:
    """Each group must appear in at least one of its accepted spellings."""
    lowered = text.lower()
    return all(any(option.lower() in lowered for option in group) for group in values)


def _ratio(part: float, whole: int) -> float | None:
    return part / whole if whole else None


def summarize(scores: list[Score], answerable: list[bool]) -> dict[str, Any]:
    pairs = list(zip(scores, answerable, strict=True))
    yes = [s for s, a in pairs if a]
    no = [s for s, a in pairs if not a]
    cited = sum(s.citations_total for s in scores)
    return {
        "answerable": len(yes),
        "unanswerable": len(no),
        "hits": sum(bool(s.hit) for s in yes),
        "hit_rate_at_5": _ratio(sum(bool(s.hit) for s in yes), len(yes)),
        "mrr_at_5": _ratio(sum(s.reciprocal_rank or 0 for s in yes), len(yes)),
        "correct": sum(bool(s.correct) for s in yes),
        "answer_correctness": _ratio(sum(bool(s.correct) for s in yes), len(yes)),
        "citations_ok": sum(s.citations_ok for s in scores),
        "citations_total": cited,
        "citation_accuracy": _ratio(sum(s.citations_ok for s in scores), cited),
        "refused_correctly": sum(s.refusal_correct for s in no),
        "refusal_accuracy": _ratio(sum(s.refusal_correct for s in no), len(no)),
        "wrongly_refused": sum(not s.refusal_correct for s in yes),
    }
