import httpx
import pytest

from app.retry import ProviderError, QuotaError, post_json

DAILY = {"error": {"message": "quota", "details": [{"quotaId": "RequestsPerDayPerProject"}]}}


async def call(
    responses: list[httpx.Response | Exception], budget: float = 5
) -> tuple[object, int]:
    calls = 0

    def handler(_: httpx.Request) -> httpx.Response:
        nonlocal calls
        item = responses[min(calls, len(responses) - 1)]
        calls += 1
        if isinstance(item, Exception):
            raise item
        return item

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        try:
            result: object = await post_json(
                client, "https://x.test", {}, {}, budget=budget, base_delay=0.001
            )
        except ProviderError as error:
            result = error
    return result, calls


async def test_retries_temporary_failures() -> None:
    result, calls = await call(
        [httpx.Response(503), httpx.ConnectError("down"), httpx.Response(200, json={"ok": 1})]
    )
    assert (result, calls) == ({"ok": 1}, 3)


@pytest.mark.parametrize(
    ("response", "kind"),
    [(httpx.Response(400), ProviderError), (httpx.Response(429, json=DAILY), QuotaError)],
)
async def test_does_not_retry_permanent_failures(
    response: httpx.Response, kind: type[Exception]
) -> None:
    result, calls = await call([response])
    assert type(result) is kind
    assert calls == 1


async def test_gives_up_when_the_wait_exceeds_the_budget() -> None:
    result, calls = await call([httpx.Response(429, headers={"retry-after": "60"})])
    assert isinstance(result, ProviderError)
    assert calls == 1


async def test_stops_after_the_last_attempt() -> None:
    result, calls = await call([httpx.Response(500)])
    assert isinstance(result, ProviderError)
    assert calls == 4
