"""Structured (JSON) calls to Gemini."""

import json
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import Settings
from app.embeddings import API
from app.retry import ProviderError, post_json


@dataclass(frozen=True)
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + other.input_tokens, self.output_tokens + other.output_tokens
        )


def read_usage(data: dict[str, Any]) -> Usage:
    meta = data.get("usageMetadata", {})
    output = meta.get("candidatesTokenCount", 0) + meta.get("thoughtsTokenCount", 0)
    return Usage(meta.get("promptTokenCount", 0), output)


async def generate_json(
    client: httpx.AsyncClient,
    settings: Settings,
    *,
    system: str,
    prompt: str,
    schema: dict[str, Any],
    budget: float,
    attempts: int = 3,
) -> tuple[Any, Usage]:
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0,
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
            "thinkingConfig": {"thinkingLevel": "minimal"},
        },
    }
    data = await post_json(
        client,
        f"{API}/{settings.gemini_model}:generateContent",
        payload,
        {"x-goog-api-key": settings.gemini_api_key.get_secret_value()},
        budget=budget,
        attempts=attempts,
    )
    try:
        parts = data["candidates"][0]["content"]["parts"]
        return json.loads("".join(p.get("text", "") for p in parts)), read_usage(data)
    except (KeyError, IndexError, ValueError) as error:
        raise ProviderError("The model returned no usable JSON") from error
