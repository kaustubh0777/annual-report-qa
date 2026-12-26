"""Embed chunks, remembering finished ones so an interrupted run continues where it stopped."""

import hashlib
import sqlite3
import struct
from collections.abc import Callable
from pathlib import Path

import httpx

from app.config import Settings
from app.embeddings import embed
from ingestion.manifest import ROOT

CACHE_PATH = ROOT / "data" / "cache" / "embeddings.sqlite"
BATCH_SIZE = 40


class EmbeddingCache:
    def __init__(self, path: Path = CACHE_PATH) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self._db = sqlite3.connect(path)
        self._db.execute("CREATE TABLE IF NOT EXISTS vectors (key TEXT PRIMARY KEY, value BLOB)")

    def get(self, key: str) -> list[float] | None:
        row = self._db.execute("SELECT value FROM vectors WHERE key = ?", (key,)).fetchone()
        return list(struct.unpack(f"<{len(row[0]) // 4}f", row[0])) if row else None

    def put(self, items: dict[str, list[float]]) -> None:
        with self._db:
            self._db.executemany(
                "INSERT OR REPLACE INTO vectors VALUES (?, ?)",
                [(key, struct.pack(f"<{len(v)}f", *v)) for key, v in items.items()],
            )

    def close(self) -> None:
        self._db.close()


def cache_key(settings: Settings, text: str) -> str:
    raw = f"{settings.embedding_model}|{settings.embedding_dimensions}|{text}"
    return hashlib.sha256(raw.encode()).hexdigest()


async def embed_all(
    client: httpx.AsyncClient,
    settings: Settings,
    cache: EmbeddingCache,
    texts: list[str],
    report_progress: Callable[[int, int], None] = lambda done, total: None,
) -> list[list[float]]:
    keys = [cache_key(settings, t) for t in texts]
    found = {key: vector for key in set(keys) if (vector := cache.get(key)) is not None}
    missing = list({k: t for k, t in zip(keys, texts, strict=True) if k not in found}.items())
    for start in range(0, len(missing), BATCH_SIZE):
        batch = missing[start : start + BATCH_SIZE]
        # Generous budget: a per-minute limit is waited out rather than treated as failure.
        vectors = await embed(client, settings, [t for _, t in batch], budget=300, attempts=8)
        done = {key: v for (key, _), v in zip(batch, vectors, strict=True)}
        cache.put(done)
        found |= done
        report_progress(min(start + BATCH_SIZE, len(missing)), len(missing))
    return [found[key] for key in keys]
