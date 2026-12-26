"""Show passages to a model as clearly marked data."""

import re

from app.search import Passage

# Text inside a report must not be able to imitate our own markers.
_MARKER = re.compile(r"<(/?)\s*(passages?|question)\b", re.I)


def neutralize(text: str) -> str:
    return _MARKER.sub(r"‹\1\2", text)


def render(passages: list[Passage], max_chars: int | None = None) -> str:
    """Number passages from 1. Those numbers are what the model cites."""
    parts = []
    for number, p in enumerate(passages, start=1):
        body = p.body[:max_chars] if max_chars else p.body
        parts.append(
            f'<passage number="{number}" source="{p.company}, {p.title}, PDF page {p.page}, '
            f'{neutralize(p.section).replace(chr(34), "")}">\n{neutralize(body)}\n</passage>'
        )
    return "<passages>\n" + "\n".join(parts) + "\n</passages>"
