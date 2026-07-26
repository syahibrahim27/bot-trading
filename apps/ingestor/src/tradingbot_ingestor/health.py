from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any

from aiohttp import web
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from redis.asyncio import Redis


@dataclass
class HealthRegistry:
    redis: Redis
    db_ping: Callable[[], Awaitable[bool]]
    exchange_checks: dict[str, Callable[[], bool]] = field(default_factory=dict)

    async def snapshot(self) -> dict[str, Any]:
        redis_ok = await self._redis_ok()
        db_ok = await self.db_ping()
        exchanges = {name: check() for name, check in self.exchange_checks.items()}
        return {
            "ok": redis_ok and db_ok and all(exchanges.values()),
            "redis": redis_ok,
            "db": db_ok,
            "exchanges": exchanges,
        }

    async def _redis_ok(self) -> bool:
        try:
            return bool(await self.redis.ping())
        except Exception:
            return False


async def create_health_app(registry: HealthRegistry) -> web.Application:
    app = web.Application()

    async def healthz(_: web.Request) -> web.Response:
        body = await registry.snapshot()
        return web.json_response(body, status=200 if body["ok"] else 503)

    async def metrics(_: web.Request) -> web.Response:
        return web.Response(body=generate_latest(), headers={"Content-Type": CONTENT_TYPE_LATEST})

    app.router.add_get("/healthz", healthz)
    app.router.add_get("/metrics", metrics)
    return app


async def start_health_server(registry: HealthRegistry, port: int) -> web.AppRunner:
    app = await create_health_app(registry)
    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "0.0.0.0", port)
    await site.start()
    return runner
