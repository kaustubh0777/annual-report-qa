import json
from pathlib import Path

import httpx
import pytest
from ingestion import embed as embed_module
from ingestion.embed import EmbeddingCache, embed_all

from app.config import Settings
from app.retry import ProviderError

SETTINGS = Settings(_env_file=None, embedding_dimensions=2)


async def test_interrupted_run_resumes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(embed_module, "BATCH_SIZE", 2)
    sent: list[str] = []
    fail_after = 1
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls > fail_after:
            return httpx.Response(400)
        texts = [r["content"]["parts"][0]["text"] for r in json.loads(request.content)["requests"]]
        sent.extend(texts)
        return httpx.Response(200, json={"embeddings": [{"values": [len(t), 1]} for t in texts]})

    cache = EmbeddingCache(tmp_path / "c.sqlite")
    texts = ["a", "bb", "ccc", "dddd", "a"]
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        with pytest.raises(ProviderError):
            await embed_all(client, SETTINGS, cache, texts)
        fail_after = 99
        vectors = await embed_all(client, SETTINGS, cache, texts)
    cache.close()
    assert [v[0] for v in vectors] == [1, 2, 3, 4, 1]
    assert sent == ["a", "bb", "ccc", "dddd"]  # nothing was paid for twice
