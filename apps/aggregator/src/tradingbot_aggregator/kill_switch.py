from __future__ import annotations

from redis.asyncio import Redis


class KillSwitch:
    def __init__(self, redis: Redis, key: str = "kill_switch:active") -> None:
        self._redis = redis
        self._key = key

    async def active(self) -> bool:
        value = await self._redis.get(self._key)
        return str(value).lower() in {"1", "true", "yes", "active"}

    async def activate(self, reason: str, ttl_seconds: int = 86_400) -> None:
        await self._redis.set(self._key, "1", ex=ttl_seconds)
        await self._redis.publish("risk_events", f"kill_switch:{reason}")

    async def deactivate(self, user: str) -> None:
        await self._redis.delete(self._key)
        await self._redis.publish("risk_events", f"kill_switch_deactivated:{user}")
