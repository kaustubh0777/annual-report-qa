"""Save real answers to the example questions, for use when live answering is unavailable.

Run: python -m evaluation.samples
"""

import asyncio
import json
from datetime import date
from typing import Any

import httpx

from app.answer import Trace, answer
from app.config import get_settings
from app.db import connect
from app.samples import PATH

# Not taken from the evaluation set, so the demo does not advertise tested questions only.
EXAMPLES = [
    "How much of Alphabet's 2025 revenue came from the United States?",
    "What does Tesla say about its Robotaxi business?",
    "Which countries make most of Apple's products?",
    "What are NVIDIA's main supply chain risks?",
    "How did Coca-Cola's operating income change in 2025?",
]


async def main() -> int:
    settings = get_settings()
    saved: list[dict[str, Any]] = []
    async with httpx.AsyncClient(timeout=60) as client, connect(settings) as db:
        cursor = await db.execute(
            "SELECT id, company, ticker, title, url FROM reports ORDER BY company"
        )
        reports = await cursor.fetchall()
        for question in EXAMPLES:
            trace, sources = Trace(), []
            async for event in answer(client, db, settings, question, trace):
                if event["type"] == "sources":
                    sources = event["sources"]
            print(f"\n{question}\n[{trace.outcome}, grade {trace.best_grade}] {trace.text}")
            print("removed:", trace.removed, "timings:", trace.timings_ms, "usage:", trace.usage)
            if trace.outcome != "answered":
                print("NOT SAVED: replace this example")
                continue
            saved.append(
                {
                    "question": question,
                    "text": trace.text,
                    "sources": [s for s in sources if s["number"] in trace.cited],
                    "saved_on": f"{date.today():%-d %B %Y}",
                }
            )
    PATH.write_text(
        json.dumps({"reports": reports, "answers": saved}, indent=1, ensure_ascii=False) + "\n"
    )
    return 0 if len(saved) == len(EXAMPLES) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
