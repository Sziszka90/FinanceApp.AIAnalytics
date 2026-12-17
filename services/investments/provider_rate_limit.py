import asyncio
import secrets
import time

from redis.asyncio import Redis

from config.settings import get_settings

_SCRIPT = """
local now = tonumber(ARGV[1])
redis.call('ZREMRANGEBYSCORE', KEYS[1], '-inf', now - 60000)
if redis.call('ZCARD', KEYS[1]) < 5 then
  redis.call('ZADD', KEYS[1], now, ARGV[2])
  redis.call('PEXPIRE', KEYS[1], 120000)
  return 0
end
local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
return math.max(1, tonumber(oldest[2]) + 60000 - now)
"""


async def wait_for_massive_slot() -> None:
    redis_url = get_settings().redis_url
    if not redis_url:
        raise RuntimeError("REDIS_URL is required for the shared Massive rate limiter")
    redis = Redis.from_url(redis_url, decode_responses=True)
    try:
        while True:
            now_ms = time.time_ns() // 1_000_000
            wait_ms = await redis.eval(
                _SCRIPT, 1, "FinanceApp:MarketData:Massive:requests", now_ms, secrets.token_hex(12)
            )
            if int(wait_ms) <= 0:
                return
            await asyncio.sleep(int(wait_ms) / 1000)
    finally:
        await redis.aclose()
