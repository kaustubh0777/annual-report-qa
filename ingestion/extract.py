"""Turn PDF pages into lines, keeping page numbers and table columns.

The reports draw tables without borders, so table finders that look for ruled lines miss
the columns. Here a wide horizontal gap between two words starts a new cell instead.
"""

import json
import os
import re
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import pdfplumber

from ingestion.manifest import ROOT, Report

CACHE_DIR = ROOT / "data" / "cache"
EXTRACT_VERSION = 2  # raise this when the output of this file changes
CELL_GAP = 0.9  # in font sizes; an ordinary space is about 0.3

_NUMBER = re.compile(r"^[$€£¥]?\(?[$€£¥]?\d[\d,]*(\.\d+)?\)?%?\)?$")
_BLANKS = {"—", "–", "-", "*", "N/A", "NM", "n/a"}
_FOOTER = re.compile(r"^(?:.*\bForm 10-K\s*\|\s*)?(\d{1,3})\.?$")
_RUNNING_HEADER = re.compile(r"^Table of Contents\b.{0,30}$", re.I)


@dataclass
class Line:
    cells: list[str]
    bold: bool

    @property
    def text(self) -> str:
        return " ".join(self.cells)


@dataclass
class Page:
    number: int  # position in the PDF file, starting at 1
    label: str | None  # number printed on the page
    lines: list[Line]


def is_value(cell: str) -> bool:
    return cell in _BLANKS or bool(_NUMBER.match(cell))


def tidy_cells(cells: list[str]) -> list[str]:
    """Rejoin symbols that the PDF positions apart from their number: '$', ')' and '%'."""
    out: list[str] = []
    for raw in cells:
        for part in _split_values(raw):
            if out and out[-1] in {"$", "€", "£", "¥", "$(", "("}:
                out[-1] += part
            elif out and part in {")", "%", ")%", "%)"}:
                out[-1] += part
            else:
                out.append(part)
    return out


def _split_values(cell: str) -> list[str]:
    """Split '$ 14,504' style runs in which every word is a value or a symbol."""
    words = cell.split()
    if len(words) > 1 and all(is_value(w) or w in {"$", "%", ")", ")%", "("} for w in words):
        return words
    return [cell]


def group_lines(words: list[dict[str, Any]]) -> list[list[dict[str, Any]]]:
    lines: list[list[dict[str, Any]]] = []
    for word in sorted(words, key=lambda w: (w["bottom"], w["x0"])):
        if lines and abs(word["bottom"] - lines[-1][0]["bottom"]) <= 2.5:
            lines[-1].append(word)
        else:
            lines.append([word])
    return [sorted(line, key=lambda w: w["x0"]) for line in lines]


def to_line(words: list[dict[str, Any]]) -> Line:
    cells: list[str] = []
    previous: dict[str, Any] | None = None
    for word in words:
        if previous and word["x0"] - previous["x1"] <= CELL_GAP * word["size"]:
            cells[-1] += " " + word["text"]
        else:
            cells.append(word["text"])
        previous = word
    bold = all("bold" in w["fontname"].lower() for w in words)
    return Line(tidy_cells(cells), bold)


def split_footer(lines: list[Line]) -> tuple[list[Line], str | None]:
    if lines and (match := _FOOTER.match(lines[-1].text)):
        return lines[:-1], match.group(1)
    return lines, None


def _extract_range(path: str, numbers: list[int]) -> list[Page]:
    pages = []
    with pdfplumber.open(path, pages=numbers) as pdf:
        for number, page in zip(numbers, pdf.pages, strict=True):
            words = page.extract_words(extra_attrs=["fontname", "size"], use_text_flow=False)
            lines, label = split_footer([to_line(group) for group in group_lines(words)])
            # Some filings repeat a "Table of Contents" link at the top of every page.
            if lines and _RUNNING_HEADER.match(lines[0].text) and number > 5:
                lines = lines[1:]
            pages.append(Page(number, label, lines))
            page.close()
    return pages


def extract(report: Report, path: Path) -> list[Page]:
    """Extract every indexed page, reusing the cached result for an unchanged file."""
    cache = (
        CACHE_DIR / f"{report.id}-{report.sha256[:12]}-{report.last_page}-v{EXTRACT_VERSION}.json"
    )
    if cache.exists():
        return [
            Page(p["number"], p["label"], [Line(**line) for line in p["lines"]])
            for p in json.loads(cache.read_text())
        ]
    # Leave some cores free so the laptop stays usable.
    workers = max(1, min(6, (os.cpu_count() or 2) - 2))
    numbers = list(range(1, report.last_page + 1))
    # Interleaved groups share the heavy pages evenly between workers.
    groups = [numbers[i :: workers * 2] for i in range(workers * 2)]
    with ProcessPoolExecutor(workers) as pool:
        results = pool.map(_extract_range, [str(path)] * len(groups), groups)
        pages = sorted((p for group in results for p in group), key=lambda p: p.number)
    cache.parent.mkdir(parents=True, exist_ok=True)
    temporary = cache.with_suffix(".part")
    temporary.write_text(json.dumps([asdict(p) for p in pages], ensure_ascii=False))
    temporary.replace(cache)
    return pages


def is_unreadable(page: Page) -> bool:
    """True when the PDF gives glyph codes such as '(cid:62)' in place of characters."""
    return sum(line.text.count("(cid:") for line in page.lines) > 5


def drop_unreadable(report: Report, pages: list[Page]) -> list[Page]:
    """Skip known unreadable pages, and stop if the list does not match reality."""
    found = [p.number for p in pages if is_unreadable(p)]
    if found != sorted(report.unreadable_pages):
        raise ValueError(
            f"{report.id}: unreadable pages {found} differ from the manifest's "
            f"{report.unreadable_pages}. Check those pages before indexing."
        )
    return [p for p in pages if p.number not in found]


def label_offsets(pages: list[Page]) -> Counter[int]:
    """How far printed page numbers sit from PDF positions. Few distinct values is healthy."""
    return Counter(p.number - int(p.label) for p in pages if p.label)
