from ingestion.chunk import MAX_CHARS, MAX_TABLE_CHARS, chunk_report
from ingestion.extract import Line, Page

from tests.unit.test_extract import report


def row(*cells: str) -> Line:
    return Line(list(cells), False)


def prose(count: int, tag: str = "x") -> list[Line]:
    return [row(f"Sentence {tag}{i} describes the business in enough words.") for i in range(count)]


def test_section_carries_over_to_later_pages() -> None:
    pages = [
        Page(4, "1", [Line(["Item 1A. Risk Factors"], True), *prose(8)]),
        Page(5, "2", prose(8, "y")),
    ]
    chunks = chunk_report(report(), pages)
    assert {c.section for c in chunks} == {"Item 1A. Risk Factors"}
    assert [(c.page, c.page_label) for c in chunks] == [(4, "1"), (5, "2")]


def test_item_mentioned_in_a_sentence_is_not_a_heading() -> None:
    page = Page(1, None, [row("Item 1A. Risk Factors discusses this."), *prose(5)])
    assert chunk_report(report(), [page])[0].section == "Opening pages"


def test_contents_page_is_skipped() -> None:
    page = Page(3, None, [row(f"Item {i}. Heading {i}") for i in range(1, 16)])
    assert chunk_report(report(), [page]) == []


def test_table_keeps_columns_and_header() -> None:
    page = Page(
        7,
        "5",
        [
            *prose(6),
            row("The following table shows sales (in millions):"),
            row("2025", "2024"),
            row("Products", "$355", "$307"),
            row("Services", "123", "109"),
        ],
    )
    table = next(c for c in chunk_report(report(), [page]) if c.kind == "table")
    assert "in millions" in table.text
    assert "| 2025 | 2024" in table.text
    assert "Products | $355 | $307" in table.text


def test_long_table_repeats_its_header() -> None:
    rows = [row(f"Line item number {i} with a long label", "1,000", "2,000") for i in range(150)]
    page = Page(1, None, [row("Balance sheet"), row("2025", "2024"), *rows])
    chunks = chunk_report(report(), [page])
    assert len(chunks) > 1
    assert all("| 2025 | 2024" in c.text and len(c.text) <= MAX_TABLE_CHARS for c in chunks)


def test_no_text_is_lost_and_size_is_limited() -> None:
    lines = prose(100)
    chunks = chunk_report(report(), [Page(1, None, lines)])
    joined = "\n".join(c.text for c in chunks)
    assert all(line.text in joined for line in lines)
    assert all(len(c.text) <= MAX_CHARS + 200 for c in chunks)


def test_ids_are_stable_and_unique() -> None:
    pages = [Page(1, None, prose(100))]
    first, second = (chunk_report(report(), pages) for _ in range(2))
    assert [c.id for c in first] == [c.id for c in second]
    assert len({c.id for c in first}) == len(first)
