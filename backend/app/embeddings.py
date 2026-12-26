"""Dense vectors from Gemini. Used by both ingestion and live questions."""

import httpx

from app.config import Settings
from app.retry import ProviderError, post_json

API = "https://generativelanguage.googleapis.com/v1beta/models"


def query_text(question: str) -> str:
    return f"task: search result | query: {question}"


def document_text(title: str, body: str) -> str:
    return f"title: {title} | text: {body}"


async def embed(
    client: httpx.AsyncClient,
    settings: Settings,
    texts: list[str],
    *,
    budget: float,
    attempts: int = 4,
) -> list[list[float]]:
    model = settings.embedding_model
    # One request object per text: several texts in one object would be merged into one vector.
    payload = {
        "requests": [
            {
                "model": f"models/{model}",
                "content": {"parts": [{"text": text}]},
                "outputDimensionality": settings.embedding_dimensions,
            }
            for text in texts
        ]
    }
    data = await post_json(
        client,
        f"{API}/{model}:batchEmbedContents",
        payload,
        {"x-goog-api-key": settings.gemini_api_key.get_secret_value()},
        budget=budget,
        attempts=attempts,
    )
    vectors = [item.get("values", []) for item in data.get("embeddings", [])]
    if len(vectors) != len(texts) or any(len(v) != settings.embedding_dimensions for v in vectors):
        raise ProviderError("The embedding response has an unexpected shape")
    return vectors
