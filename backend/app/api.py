"""HTTP routes."""

import asyncio
import hmac
import json
import logging
from collections.abc import AsyncIterator
from time import monotonic
from typing import Annotated, Any

import httpx
import psycopg
from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field, StringConstraints

from app import samples
from app.answer import Event, Trace, answer
from app.config import Settings, get_settings
from app.db import Connection, connect
from app.retry import ProviderError
from app.search import search
from app.usage import Allowance, delete_old_rows, save_log, take_allowance

logging.basicConfig(level=logging.INFO)
# httpx logs full URLs at INFO level; keep provider traffic out of the logs.
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("app")

app = FastAPI(title="Annual Report Q&A", docs_url=None, redoc_url=None, openapi_url=None)

Question = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=400)]
ReportId = Annotated[str, StringConstraints(pattern=r"^[a-z0-9-]{1,40}$")]


class Ask(BaseModel):
    question: Question
    reports: list[ReportId] = Field(default_factory=list, max_length=10)


def client_address(request: Request) -> str:
    """Vercel overwrites these headers, so visitors cannot fake them there."""
    forwarded = request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or (request.client.host if request.client else "unknown")


def _sse(event: Event) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


def _saved_events(reason: str, ask: Ask) -> list[Event]:
    """What to show when a live answer is not possible."""
    events: list[Event] = [{"type": "unavailable", "reason": reason}]
    if saved := samples.find(ask.question, ask.reports):
        events.append({"type": "saved", "answer": saved})
    return events


async def _answer_events(ask: Ask, address: str, settings: Settings) -> AsyncIterator[Event]:
    started = monotonic()
    trace = Trace()
    try:
        async with asyncio.timeout(settings.request_seconds), connect(settings) as db:
            allowance = await take_allowance(db, settings, address)
            if allowance is not Allowance.OK:
                for event in _saved_events(allowance.value, ask):
                    yield event
                return
            try:
                async with httpx.AsyncClient(timeout=30) as client:
                    async for event in answer(
                        client, db, settings, ask.question, trace, reports=ask.reports or None
                    ):
                        yield event
            finally:
                await _log(db, trace, started)
    except (ProviderError, psycopg.Error, TimeoutError) as error:
        log.error("question failed: %s", type(error).__name__)
        if trace.text:
            yield {"type": "reset"}
        for event in _saved_events("error", ask):
            yield event


async def _log(db: Connection, trace: Trace, started: float) -> None:
    total = round((monotonic() - started) * 1000)
    log.info(
        "question outcome=%s model=%s total_ms=%d tokens_in=%d tokens_out=%d",
        trace.outcome,
        trace.model,
        total,
        trace.usage.input_tokens,
        trace.usage.output_tokens,
    )
    try:
        await save_log(db, trace, total)
    except psycopg.Error as error:
        log.warning("could not save the log row: %s", type(error).__name__)


@app.post("/api/ask")
async def ask_question(ask: Ask, request: Request) -> StreamingResponse:
    events = _answer_events(ask, client_address(request), get_settings())
    return StreamingResponse(
        (_sse(event) async for event in events),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


@app.get("/api/info")
async def info() -> dict[str, Any]:
    """Reports for the filter, plus the example questions. Works even if the database is down."""
    saved = samples.load()
    try:
        async with connect(get_settings()) as db:
            cursor = await db.execute(
                "SELECT id, company, ticker, title, url FROM reports ORDER BY company"
            )
            reports: list[Any] = await cursor.fetchall()
    except (psycopg.Error, TimeoutError):
        reports = saved["reports"]
    return {"reports": reports, "examples": [a["question"] for a in saved["answers"]]}


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/cron/health")
async def scheduled_health(authorization: Annotated[str, Header()] = "") -> dict[str, Any]:
    """Daily check: the index answers a real keyword search. Also removes old log rows."""
    settings = get_settings()
    expected = f"Bearer {settings.cron_secret.get_secret_value()}"
    if not settings.cron_secret or not hmac.compare_digest(
        authorization.encode(), expected.encode()
    ):
        raise HTTPException(status_code=401)
    try:
        async with connect(settings) as db:
            found = await search(db, "total net sales revenue", None, limit=1)
            await delete_old_rows(db)
            cursor = await db.execute("SELECT count(*) AS n FROM chunks")
            row = await cursor.fetchone()
    except (psycopg.Error, TimeoutError) as error:
        raise HTTPException(status_code=503, detail="database unavailable") from error
    if not found or not row:
        raise HTTPException(status_code=503, detail="the search index is empty")
    return {"status": "ok", "chunks": row["n"]}
