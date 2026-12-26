import pytest

from app.citations import SentenceSplitter, check
from tests.unit.test_rerank import passage

SOURCES = [
    passage("a", "(in millions)\n| 2026 | 2025\nTotal net sales | $478,834 | $416,161"),
    passage("b", "Gross margin was 48.8% in 2026. Bitcoin held: 11,509 units. Loss (321)."),
]


def split(text: str, size: int) -> list[str]:
    splitter = SentenceSplitter()
    out = [s for i in range(0, len(text), size) for s in splitter.feed(text[i : i + size])]
    return [s.strip() for s in [*out, splitter.finish()] if s.strip()]


@pytest.mark.parametrize("size", [1, 3, 7, 1000])
def test_splitting_does_not_depend_on_stream_pieces(size: int) -> None:
    text = (
        "Sales in the U.S. Market rose [1]. Margin was 48.8% [2].\n- Item one [1]\n- Item two. [2]"
    )
    assert split(text, size) == [
        "Sales in the U.S. Market rose [1].",
        "Margin was 48.8% [2].",
        "- Item one [1]",
        "- Item two. [2]",
    ]


def test_citation_after_the_full_stop_stays_with_its_sentence() -> None:
    assert split("Sales rose. [1] Margin fell. [2]", 1) == ["Sales rose. [1]", "Margin fell. [2]"]


@pytest.mark.parametrize(
    "sentence",
    [
        "Total net sales were $478,834 million in 2026 [1].",
        "Total net sales were $478.8 billion [1].",
        "Total net sales were about $479 billion [1].",
        "It held 11,509 units and margin was 48.8% [2].",
        "Its Form 10-K reports a loss of $321 million [2].",
        "Sales and margin are in the filing [1, 2].",
    ],
)
def test_supported_sentences_pass(sentence: str) -> None:
    assert check(sentence, SOURCES).problem is None


@pytest.mark.parametrize(
    ("sentence", "problem"),
    [
        ("Net sales rose.", "no citation"),
        ("Net sales rose [7].", "unknown source"),
        ("Net sales were $999,999 million [1].", "999999"),
        ("Net sales were $478.9 billion [1].", "478.9"),
        ("Margin was 48.8% [1].", "48.8"),  # true, but the cited passage does not say it
        ("Net sales grew 15% [1].", "15"),
    ],
)
def test_unsupported_sentences_fail(sentence: str, problem: str) -> None:
    assert problem in (check(sentence, SOURCES).problem or "")


def test_only_years_may_come_from_the_question() -> None:
    assert check("In 2019 sales rose [1].", SOURCES, "What about 2019?").problem is None
    assert check("Sales were 777 [1].", SOURCES, "Were sales 777?").problem
