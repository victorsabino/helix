from typing import AsyncGenerator, Optional

import redis.asyncio as redis

from app.config import settings

_redis_pool: Optional[redis.Redis] = None


async def get_redis() -> AsyncGenerator[redis.Redis, None]:
    global _redis_pool
    if _redis_pool is None:
        _redis_pool = redis.from_url(settings.REDIS_URL, decode_responses=True)
    return _redis_pool


async def get_db():
    # Placeholder — returns None until DB is wired up
    return None
