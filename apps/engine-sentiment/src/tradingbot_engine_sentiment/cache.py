from __future__ import annotations

import hashlib

from redis.asyncio import Redis

from tradingbot_engine_sentiment.schemas import NormalizedItem


def content_hash(item: NormalizedItem) -> str:
    raw = f"{item.title.strip().lower()}|{item.url.strip().lower()}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class DedupCache:
    def __init__(self, redis: Redis, key: str = "seen:articles", ttl_seconds: int = 86_400) -> None:
        self._redis = redis
        self._key = key
        self._ttl_seconds = ttl_seconds

    async def mark_new(self, item: NormalizedItem) -> bool:
        digest = content_hash(item)
        added = await self._redis.sadd(self._key, digest)
        await self._redis.expire(self._key, self._ttl_seconds)
        return int(added) == 1
