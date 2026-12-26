import json
from collections.abc import AsyncIterator, Iterator
from typing import Any

import httpx
import psycopg
import pytest
from ingestion.upload import SCHEMA
from pydantic import SecretStr

from app import api, samples
from app.answer import Trace
from app.config import Settings
from app.retry import ProviderError
from main import app

pytestmark = pytest.mark.integration
SAVED = {"question": "What were net sales?", "text": "Saved text [1].", "sources": []}


@pytest.fixture
def settings(postgres_uri: str, monkeypatch: pytest.MonkeyPatch) -> Iterator[Settings]:
    with psycopg.connect(postgres_uri) as db:
        db.execute(SCHEMA.read_text().encode())
    values = Settings(
        _env_file=None,
        database_url=SecretStr(postgres_uri),
        cron_secret=SecretStr("cron"),
        visitor_hash_salt=SecretStr("salt"),
        daily_cap=3,
        visitor_daily_cap=2,
    )
    monkeypatch.setattr(api, "get_settings", lambda: values)
    monkeypatch.setattr(samples, "load", lambda: {"reports": [{"id": "x"}], "answers": [SAVED]})
    yield values
    with psycopg.connect(postgres_uri) as db:
        db.execute(
            "DROP TABLE chunks, reports, terms, index_info, daily_usage, request_logs CASCADE"
        )


@pytest.fixture
def live(monkeypatch: pytest.MonkeyPatch) -> None:
    async def fake(*args: Any, **_: Any) -> AsyncIterator[dict[str, Any]]:
        trace: Trace = args[4]
        trace.outcome = "answered"
        yield {"type": "text", "text": "Hi [1]."}

    monkeypatch.setattr(api, "answer", fake)


async def ask(address: str = "1.1.1.1", **body: Any) -> tuple[int, list[dict[str, Any]]]:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            "/api/ask",
            json={"question": "What were net sales"} | body,
            headers={"x-forwarded-for": address},
        )
    lines = [line[6:] for line in response.text.splitlines() if line.startswith("data: ")]
    return response.status_code, [json.loads(line) for line in lines]


async def get(path: str, **headers: str) -> httpx.Response:
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as client:
        return await client.get(path, headers=headers)


@pytest.mark.usefixtures("live")
async def test_caps_persist_and_offer_saved_answers(settings: Settings, postgres_uri: str) -> None:
    kinds = []
    for address in ["1.1.1.1", "1.1.1.1", "1.1.1.1", "2.2.2.2", "3.3.3.3"]:
        _, events = await ask(address)
        kinds.append(events[0].get("reason", events[0]["type"]))
    assert kinds == ["text", "text", "visitor_limit", "text", "daily_limit"]
    assert events[1] == {"type": "saved", "answer": SAVED}
    with psycopg.connect(postgres_uri) as db:
        rows = db.execute("SELECT visitor, used FROM daily_usage ORDER BY used").fetchall()
        logs = db.execute("SELECT count(*) FROM request_logs").fetchone()
    assert [used for _, used in rows] == [1, 2, 3]  # refused questions are not counted
    assert not any("1.1.1.1" in visitor for visitor, _ in rows)
    assert logs == (3,)


async def test_provider_failure_falls_back(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, postgres_uri: str
) -> None:
    async def broken(*_: Any, **__: Any) -> AsyncIterator[dict[str, Any]]:
        raise ProviderError("down")
        yield {}

    monkeypatch.setattr(api, "answer", broken)
    _, events = await ask()
    assert [e["type"] for e in events] == ["unavailable", "saved"]
    with psycopg.connect(postgres_uri) as db:
        assert db.execute("SELECT outcome FROM request_logs").fetchall() == [("error",)]


async def test_database_down(settings: Settings, monkeypatch: pytest.MonkeyPatch) -> None:
    broken = settings.model_copy(
        update={"database_url": SecretStr("postgresql://127.0.0.1:1/none")}
    )
    monkeypatch.setattr(api, "get_settings", lambda: broken)
    _, events = await ask(question="Something else entirely")
    assert events == [{"type": "unavailable", "reason": "error"}]
    assert (await get("/api/info")).json()["reports"] == [{"id": "x"}]
    assert (await get("/api/cron/health", authorization="Bearer cron")).status_code == 503


@pytest.mark.parametrize(
    "body",
    [
        {"question": "  "},
        {"question": "x" * 401},
        {"reports": ["Robert'); DROP TABLE--"]},
        {"reports": ["a"] * 11},
    ],
)
async def test_input_limits(settings: Settings, body: dict[str, Any]) -> None:
    status, _ = await ask(**body)
    assert status == 422


async def test_scheduled_check_needs_its_secret(settings: Settings) -> None:
    assert (await get("/api/cron/health")).status_code == 401
    assert (await get("/api/cron/health", authorization="Bearer no")).status_code == 401
    empty = await get("/api/cron/health", authorization="Bearer cron")
    assert (empty.status_code, empty.json()["detail"]) == (503, "the search index is empty")
