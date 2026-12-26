"""Daily caps and request logs, both kept in Postgres so they survive restarts."""

import hashlib
import hmac
import json
from datetime import UTC, date, datetime
from enum import StrEnum
from zoneinfo import ZoneInfo

from app.answer import Trace
from app.config import Settings
from app.db import Connection

# Google resets its daily quota at midnight Pacific time, so the cap follows the same clock.
QUOTA_ZONE = ZoneInfo("America/Los_Angeles")
KEEP_DAYS = 30


class Allowance(StrEnum):
    OK = "ok"
    VISITOR_LIMIT = "visitor_limit"
    DAILY_LIMIT = "daily_limit"


def quota_day(now: datetime | None = None) -> date:
    return (now or datetime.now(UTC)).astimezone(QUOTA_ZONE).date()


def visitor_id(settings: Settings, address: str, day: date) -> str:
    """A hash that cannot be turned back into an address and changes every day."""
    key = settings.visitor_hash_salt.get_secret_value().encode()
    return hmac.new(key, f"{day}|{address}".encode(), hashlib.sha256).hexdigest()[:32]


async def _take(db: Connection, day: date, visitor: str, cap: int) -> bool:
    # One statement, so simultaneous requests cannot slip past the cap together.
    cursor = await db.execute(
        """INSERT INTO daily_usage AS u (day, visitor, used)
           SELECT %s, %s, 1 WHERE %s > 0
           ON CONFLICT (day, visitor) DO UPDATE SET used = u.used + 1 WHERE u.used < %s
           RETURNING used""",
        (day, visitor, cap, cap),
    )
    return await cursor.fetchone() is not None


class _Refused(Exception):
    pass


async def take_allowance(db: Connection, settings: Settings, address: str) -> Allowance:
    """Use up one question, unless the visitor or the whole site has reached its cap."""
    day = quota_day()
    result = Allowance.OK
    try:
        async with db.transaction():
            if not await _take(
                db, day, visitor_id(settings, address, day), settings.visitor_daily_cap
            ):
                result = Allowance.VISITOR_LIMIT
                raise _Refused
            if not await _take(db, day, "", settings.daily_cap):
                result = Allowance.DAILY_LIMIT
                raise _Refused  # also gives the visitor's question back
    except _Refused:
        pass
    return result


async def save_log(db: Connection, trace: Trace, total_ms: int) -> None:
    await db.execute(
        """INSERT INTO request_logs (outcome, model, input_tokens, output_tokens, total_ms,
               timings_ms, reranked, keyword_only, citations, removed)
           VALUES (%s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s, %s)""",
        (
            trace.outcome,
            trace.model,
            trace.usage.input_tokens,
            trace.usage.output_tokens,
            total_ms,
            json.dumps(trace.timings_ms),
            trace.reranked,
            trace.keyword_only,
            len(trace.cited),
            len(trace.removed),
        ),
    )


async def delete_old_rows(db: Connection) -> None:
    await db.execute(
        "DELETE FROM request_logs WHERE created_at < now() - make_interval(days => %s)",
        (KEEP_DAYS,),
    )
    await db.execute("DELETE FROM daily_usage WHERE day < %s::date - %s", (quota_day(), KEEP_DAYS))
