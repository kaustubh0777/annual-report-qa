"""Stream answer text from Gemini, or from Groq as the backup."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.config import Settings
from app.embeddings import API
from app.gemini import Usage, read_usage
from app.retry import ProviderError

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MAX_OUTPUT_TOKENS = 1200


async def _events(
    client: httpx.AsyncClient, url: str, payload: dict[str, Any], headers: dict[str, str]
) -> AsyncIterator[dict[str, Any]]:
    try:
        async with client.stream("POST", url, json=payload, headers=headers) as response:
            if not response.is_success:
                await response.aread()
                raise ProviderError(f"HTTP {response.status_code}")
            async for line in response.aiter_lines():
                if line.startswith("data:") and line[5:].strip() not in {"", "[DONE]"}:
                    yield json.loads(line[5:])
    except (httpx.TransportError, ValueError) as error:
        raise ProviderError(type(error).__name__) from error


async def stream_gemini(
    client: httpx.AsyncClient, settings: Settings, system: str, prompt: str
) -> AsyncIterator[str | Usage]:
    payload = {
        "systemInstruction": {"parts": [{"text": system}]},
        "contents": [{"role": "user", "parts": [{"text": prompt}]}],
        "generationConfig": {
            "temperature": 0,
            "maxOutputTokens": MAX_OUTPUT_TOKENS,
            "thinkingConfig": {"thinkingLevel": "minimal"},
        },
    }
    url = f"{API}/{settings.gemini_model}:streamGenerateContent?alt=sse"
    headers = {"x-goog-api-key": settings.gemini_api_key.get_secret_value()}
    usage, reason = Usage(), None
    async for event in _events(client, url, payload, headers):
        if "usageMetadata" in event:
            usage = read_usage(event)
        for candidate in event.get("candidates", [])[:1]:
            reason = candidate.get("finishReason", reason)
            for part in candidate.get("content", {}).get("parts", []):
                if part.get("text") and not part.get("thought"):
                    yield part["text"]
    if reason != "STOP":
        raise ProviderError(f"The answer ended early: {reason}")
    yield usage


async def stream_groq(
    client: httpx.AsyncClient, settings: Settings, system: str, prompt: str
) -> AsyncIterator[str | Usage]:
    payload = {
        "model": settings.groq_model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        "temperature": 0,
        "max_completion_tokens": MAX_OUTPUT_TOKENS,
        "reasoning_effort": "low",
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    headers = {"Authorization": f"Bearer {settings.groq_api_key.get_secret_value()}"}
    usage, reason = Usage(), None
    async for event in _events(client, GROQ_URL, payload, headers):
        if counts := event.get("usage"):
            usage = Usage(counts.get("prompt_tokens", 0), counts.get("completion_tokens", 0))
        for choice in event.get("choices", [])[:1]:
            reason = choice.get("finish_reason") or reason
            if text := choice.get("delta", {}).get("content"):
                yield text
    if reason != "stop":
        raise ProviderError(f"The answer ended early: {reason}")
    yield usage


async def with_deadline(
    stream: AsyncIterator[str | Usage], first: float, total: float
) -> AsyncIterator[str | Usage]:
    """Fail a stream that is slow to start or slow to finish."""
    loop = asyncio.get_running_loop()
    end = loop.time() + total
    limit = min(first, total)
    while True:
        try:
            async with asyncio.timeout(limit):
                item = await anext(stream)
        except StopAsyncIteration:
            return
        except TimeoutError as error:
            raise ProviderError("The model took too long") from error
        yield item
        limit = max(0.01, end - loop.time())
