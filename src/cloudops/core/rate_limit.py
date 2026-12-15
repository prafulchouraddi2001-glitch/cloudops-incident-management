from functools import lru_cache
from time import time_ns
from uuid import UUID, uuid4

from redis import Redis

from cloudops.core.config import get_settings

RATE_LIMIT_SCRIPT = """
local key = KEYS[1]
local now = tonumber(ARGV[1])
local window = tonumber(ARGV[2])
local limit = tonumber(ARGV[3])
local member = ARGV[4]

redis.call("ZREMRANGEBYSCORE", key, "-inf", now - window)

local count = redis.call("ZCARD", key)

if count >= limit then
    local oldest = redis.call("ZRANGE", key, 0, 0, "WITHSCORES")
    local retry_after = window

    if oldest[2] then
        retry_after = tonumber(oldest[2]) + window - now
    end

    redis.call("PEXPIRE", key, window)
    return {0, math.max(1, retry_after)}
end

redis.call("ZADD", key, now, member)
redis.call("PEXPIRE", key, window)

return {1, 0}
"""


@lru_cache
def get_redis_client() -> Redis:
    settings = get_settings()
    return Redis.from_url(settings.redis_url, decode_responses=True)


def check_rate_limit(integration_id: UUID) -> tuple[bool, int]:
    settings = get_settings()

    window_ms = settings.alert_ingestion_rate_limit_window_seconds * 1000
    now_ms = time_ns() // 1_000_000

    result = get_redis_client().eval(
        RATE_LIMIT_SCRIPT,
        1,
        f"alert-ingestion:{integration_id}",
        now_ms,
        window_ms,
        settings.alert_ingestion_rate_limit_requests,
        str(uuid4()),
    )

    allowed = bool(result[0])
    retry_after_ms = int(result[1])

    retry_after_seconds = (
        (retry_after_ms + 999) // 1000
        if retry_after_ms > 0
        else 0
    )

    return allowed, retry_after_seconds
