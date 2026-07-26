from __future__ import annotations

from datetime import UTC, datetime

import pytest

from tradingbot_engine_sentiment.cache import DedupCache, content_hash
from tradingbot_engine_sentiment.schemas import NormalizedItem


class FakeRedis:
    def __init__(self) -> None:
        self.values: set[str] = set()
        self.ttl: int | None = None

    async def sadd(self, key: str, value: str) -> int:
        if value in self.values:
            return 0
        self.values.add(value)
        return 1

    async def expire(self, key: str, ttl: int) -> bool:
        self.ttl = ttl
        return True


def item(title: str = "Bitcoin rally") -> NormalizedItem:
    return NormalizedItem(
        id="1",
        source="coindesk",
        ts=datetime.now(tz=UTC),
        title=title,
        url="https://example.com/a",
    )


def test_content_hash_uses_title_and_link() -> None:
    assert content_hash(item("Bitcoin rally")) == content_hash(item(" bitcoin RALLY "))


@pytest.mark.asyncio
async def test_dedup_cache_marks_only_new_items() -> None:
    redis = FakeRedis()
    cache = DedupCache(redis, ttl_seconds=10)  # type: ignore[arg-type]

    assert await cache.mark_new(item()) is True
    assert await cache.mark_new(item()) is False
    assert redis.ttl == 10
