"""Database connections."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import psycopg
from psycopg.rows import DictRow, dict_row

from app.config import Settings

Connection = psycopg.AsyncConnection[DictRow]


@asynccontextmanager
async def connect(settings: Settings) -> AsyncIterator[Connection]:
    """Open one connection. Neon's pooler does the pooling, so functions hold none open."""
    options: dict[str, Any] = {"connect_timeout": 8, "autocommit": True}
    connection = await psycopg.AsyncConnection.connect(
        settings.database_url.get_secret_value(),
        row_factory=dict_row,
        prepare_threshold=None,  # prepared statements do not survive a transaction pooler
        **options,
    )
    try:
        yield connection
    finally:
        await connection.close()
