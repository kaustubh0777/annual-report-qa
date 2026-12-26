"""HTTP calls with a deadline, exponential backoff and jitter."""

import asyncio
import random
import re
import time
from typing import Any

import httpx

RETRY_STATUSES = {429, 500, 502, 503, 504}


class ProviderError(RuntimeError):
    """An AI provider could not answer. The message never contains keys."""


class QuotaError(ProviderError):
    """A daily quota is used up, so retrying today is pointless."""


def _error_details(response: httpx.Response) -> tuple[str, float | None, bool]:
    """Return (message, seconds the server asks us to wait, is it a daily limit)."""
    wait: float | None = None
    try:
        error = response.json().get("error", {})
        message = str(error.get("message", ""))[:300]
        details = str(error.get("details", ""))
    except (ValueError, AttributeError):
        message, details = "", ""
    if header := response.headers.get("retry-after"):
        try:
            wait = float(header)
        except ValueError:
            wait = None
    if match := re.search(r"'retryDelay': '([\d.]+)s'", details):
        wait = float(match.group(1))
    daily = "PerDay" in details or "per day" in message.lower()
    return message, wait, response.status_code == 429 and daily


async def post_json(
    client: httpx.AsyncClient,
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str],
    *,
    budget: float,
    attempts: int = 4,
    base_delay: float = 0.5,
) -> dict[str, Any]:
    """POST and return JSON. Gives up once `budget` seconds would be exceeded."""
    deadline = time.monotonic() + budget
    problem = "no attempt was made"
    for attempt in range(attempts):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        wait: float | None = None
        try:
            async with asyncio.timeout(remaining):
                response = await client.post(url, json=payload, headers=headers)
            if response.is_success:
                data: dict[str, Any] = response.json()
                return data
            message, wait, daily = _error_details(response)
            problem = f"HTTP {response.status_code} {message}".strip()
            if daily:
                raise QuotaError(problem)
            if response.status_code not in RETRY_STATUSES:
                raise ProviderError(problem)
        except (TimeoutError, httpx.TransportError, ValueError) as error:
            problem = type(error).__name__
        # Jitter keeps many clients from retrying in step.
        backoff = base_delay * 2**attempt
        delay = max(wait or 0, random.uniform(backoff / 2, backoff))  # noqa: S311
        if attempt == attempts - 1 or time.monotonic() + delay >= deadline:
            break
        await asyncio.sleep(delay)
    raise ProviderError(problem)
