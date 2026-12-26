"""Split pages into searchable passages.

A chunk never crosses a page, so each citation points at exactly one page.
"""

import re
import uuid
from dataclasses import dataclass

from ingestion.extract import Line, Page, is_value
from ingestion.manifest import Report

MAX_CHARS = 1800
MIN_CHARS = 200
MAX_TABLE_CHARS = 2800
OVERLAP_LINES = 2
NAMESPACE = uuid.UUID("6f0a3c0e-9f4e-4d0b-8d0e-3a1f5b8c2d11")

_ITEM = re.compile(r"^item\s*(\d{1,2}[abc]?)\s*\.?\s+(\S.*)$", re.I)
_YEAR = re.compile(r"^(?:19|20)\d\d$")


@dataclass
class Chunk:
    id: str
    report_id: str
    page: int
    page_label: str | None
    section: str
    kind: str  # "text" or "table"
    text: str


@dataclass
class Block:
    kind: str
    lines: list[str]
    header: list[str]


def section_heading(line: Line) -> str | None:
    match = _ITEM.match(line.text.strip())
    if match and line.bold and len(line.text) < 200:
        return f"Item {match.group(1).upper()}. {match.group(2).strip()}"
    if line.bold and line.text.strip().lower() == "signatures":
        return "Signatures"
    return None


def is_contents_page(page: Page) -> bool:
    return sum(bool(_ITEM.match(line.text)) for line in page.lines) >= 12


def value_count(line: Line) -> int:
    """Number of value cells at the end of the line."""
    count = 0
    for cell in reversed(line.cells):
        if not is_value(cell):
            break
        count += 1
    return count


def is_row(line: Line) -> bool:
    return len(line.cells) > value_count(line) >= 1


def render_row(line: Line) -> str:
    count = value_count(line)
    label = " ".join(line.cells[: len(line.cells) - count])
    return " | ".join([label, *line.cells[len(line.cells) - count :]])


def split_blocks(lines: list[Line]) -> list[Block]:
    """Separate tables from prose. Two nearby rows with aligned values start a table."""
    blocks: list[Block] = []
    prose: list[Line] = []
    index = 0
    while index < len(lines):
        end = _table_end(lines, index) if is_row(lines[index]) else None
        if end is None:
            prose.append(lines[index])
            index += 1
            continue
        header: list[Line] = []
        while prose and len(header) < 5 and _looks_like_header(prose[-1]):
            header.insert(0, prose.pop())
        if prose:
            blocks.append(Block("text", [p.text for p in prose], []))
            prose = []
        blocks.append(
            Block("table", [render_row(r) for r in lines[index:end]], _render_header(header))
        )
        index = end
    if prose:
        blocks.append(Block("text", [p.text for p in prose], []))
    return blocks


def _table_end(lines: list[Line], start: int) -> int | None:
    rows, last_row = 0, start
    for position in range(start, len(lines)):
        line = lines[position]
        if is_row(line) or value_count(line) == len(line.cells):
            rows += is_row(line)
            last_row = position
        elif position - last_row > 2 or len(line.text) > 110:
            break
    return last_row + 1 if rows >= 2 else None


def _looks_like_header(line: Line) -> bool:
    text = line.text.strip()
    return (len(text) <= 130 and not text.endswith((".", ";"))) or bool(text.endswith(":"))


def _render_header(header: list[Line]) -> list[str]:
    rendered = [line.text for line in header]
    if header and header[-1].cells and all(_YEAR.match(c) for c in header[-1].cells):
        rendered[-1] = " | ".join(["", *header[-1].cells]).strip()
    return rendered


def _pack(block: Block) -> list[str]:
    """Group lines up to the size limit. Tables repeat their header, prose overlaps."""
    limit = MAX_TABLE_CHARS if block.kind == "table" else MAX_CHARS
    pieces: list[str] = []
    current: list[str] = list(block.header)
    fresh = 0
    for line in block.lines:
        if fresh and sum(len(x) + 1 for x in current) + len(line) > limit:
            pieces.append("\n".join(current))
            carry = block.header if block.kind == "table" else current[-OVERLAP_LINES:]
            current, fresh = list(carry), 0
        current.append(line)
        fresh += 1
    if fresh:
        pieces.append("\n".join(current))
    return pieces


def chunk_page(report: Report, page: Page, section: str) -> tuple[list[Chunk], str]:
    """Return the page's chunks and the section still open at the end of the page."""
    if is_contents_page(page):
        return [], section
    groups: list[tuple[str, list[Line]]] = [(section, [])]
    for line in page.lines:
        if heading := section_heading(line):
            section = heading
            groups.append((section, []))
        groups[-1][1].append(line)

    drafts: list[tuple[str, str, str]] = []
    for name, lines in groups:
        for block in split_blocks(lines):
            for text in _pack(block):
                # A tiny paragraph means little alone, so attach it to its neighbour.
                if (
                    drafts
                    and drafts[-1][0] == name
                    and min(len(text), len(drafts[-1][2])) < MIN_CHARS
                    and len(text) + len(drafts[-1][2]) < MAX_TABLE_CHARS
                ):
                    _, kind, before = drafts.pop()
                    merged = "table" if "table" in (kind, block.kind) else "text"
                    drafts.append((name, merged, f"{before}\n{text}"))
                else:
                    drafts.append((name, block.kind, text))

    chunks = []
    for order, (name, kind, text) in enumerate(drafts):
        # The same content always gets the same id, which makes re-running safe.
        key = f"{report.id}|{report.sha256}|{page.number}|{order}|{name}|{text}"
        chunk_id = str(uuid.uuid5(NAMESPACE, key))
        chunks.append(Chunk(chunk_id, report.id, page.number, page.label, name, kind, text))
    return chunks, section


def chunk_report(report: Report, pages: list[Page]) -> list[Chunk]:
    section, chunks = "Opening pages", []
    for page in pages:
        page_chunks, section = chunk_page(report, page, section)
        chunks.extend(page_chunks)
    return chunks
