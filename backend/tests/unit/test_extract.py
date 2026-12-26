import pytest
from ingestion.extract import (
    Line,
    Page,
    drop_unreadable,
    group_lines,
    split_footer,
    tidy_cells,
    to_line,
)
from ingestion.manifest import Report


def word(text: str, x0: float, bottom: float = 100, font: str = "Sans") -> dict[str, object]:
    return {
        "text": text,
        "x0": x0,
        "x1": x0 + 5 * len(text),
        "bottom": bottom,
        "size": 10,
        "fontname": font,
    }


def report(**changes: object) -> Report:
    values: dict[str, object] = {
        "id": "acme-2025",
        "company": "Acme",
        "ticker": "ACME",
        "title": "Form 10-K",
        "fiscal_year": 2025,
        "period_end": "2025-12-31",
        "url": "https://example.com/a.pdf",
        "sha256": "0" * 64,
        "last_page": 9,
    }
    return Report.model_validate(values | changes)


def test_wide_gaps_become_columns() -> None:
    line = to_line([word("Net", 0), word("sales", 18), word("478,834", 200), word("416,161", 300)])
    assert line.cells == ["Net sales", "478,834", "416,161"]


def test_symbols_rejoin_their_number() -> None:
    assert tidy_cells(["Products", "$", "355,533", "(12", ")%"]) == [
        "Products",
        "$355,533",
        "(12)%",
    ]
    assert tidy_cells(["Land", "$ 265", "$ 226"]) == ["Land", "$265", "$226"]


def test_words_on_one_baseline_share_a_line() -> None:
    lines = group_lines([word("b", 50, 100.5), word("a", 0, 100), word("c", 0, 115)])
    assert [[w["text"] for w in line] for line in lines] == [["a", "b"], ["c"]]


@pytest.mark.parametrize(
    ("last", "label"),
    [
        ("32", "32"),
        ("Apple Inc. | 2026 Form 10-K | 32", "32"),
        ("45.", "45"),
        ("2025", None),
        ("Total 32", None),
    ],
)
def test_printed_page_number(last: str, label: str | None) -> None:
    lines, found = split_footer([Line(["Body"], False), Line([last], False)])
    assert found == label
    assert len(lines) == (1 if label else 2)


def test_unreadable_pages_must_match_the_manifest() -> None:
    good = Page(1, None, [Line(["Hello"], False)])
    bad = Page(2, None, [Line(["(cid:62)" * 10], False)])
    assert drop_unreadable(report(unreadable_pages=[2]), [good, bad]) == [good]
    with pytest.raises(ValueError, match="unreadable pages"):
        drop_unreadable(report(), [good, bad])
