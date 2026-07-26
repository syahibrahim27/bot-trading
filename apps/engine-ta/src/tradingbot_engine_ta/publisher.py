from __future__ import annotations

import json
from typing import Protocol, TypeAlias, cast
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from tradingbot_engine_ta.observability import SIGNALS_EMITTED_TOTAL
from tradingbot_engine_ta.schemas import TASignal

StreamValue: TypeAlias = bytes | bytearray | memoryview | str | int | float
StreamFields: TypeAlias = dict[StreamValue, StreamValue]


def strip_prisma_query_params(database_url: str) -> str:
    parts = urlsplit(database_url)
    query = urlencode(
        [(key, value) for key, value in parse_qsl(parts.query) if key not in {"schema"}]
    )
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


def async_sqlalchemy_url(database_url: str) -> str:
    stripped = strip_prisma_query_params(database_url)
    if stripped.startswith("postgresql://"):
        return stripped.replace("postgresql://", "postgresql+asyncpg://", 1)
    return stripped


class SignalSink(Protocol):
    async def publish(self, signal: TASignal) -> None:
        raise NotImplementedError

    async def close(self) -> None:
        raise NotImplementedError


class SignalPublisher:
    def __init__(
        self,
        redis: Redis,
        engine: AsyncEngine,
        stream: str,
        maxlen: int,
    ) -> None:
        self._redis = redis
        self._engine = engine
        self._session_factory = async_sessionmaker(engine, expire_on_commit=False)
        self._stream = stream
        self._maxlen = maxlen

    @classmethod
    def create(
        cls,
        redis_url: str,
        database_url: str,
        stream: str,
        maxlen: int,
    ) -> SignalPublisher:
        return cls(
            Redis.from_url(redis_url, decode_responses=True),
            create_async_engine(async_sqlalchemy_url(database_url), pool_pre_ping=True),
            stream,
            maxlen,
        )

    async def publish(self, signal: TASignal) -> None:
        payload = signal.redis_fields()
        await self._redis.xadd(
            self._stream,
            cast(StreamFields, payload),
            maxlen=self._maxlen,
            approximate=True,
        )
        async with self._session_factory() as session:
            async with session.begin():
                await session.execute(
                    text(
                        """
                        INSERT INTO signals (
                            ts, strategy, symbol, timeframe, side, confidence,
                            score, features, raw_output
                        )
                        VALUES (
                            :ts, 'ta', :symbol, :timeframe, :side, :confidence,
                            :score, CAST(:features AS jsonb), CAST(:raw_output AS jsonb)
                        )
                        """
                    ),
                    {
                        "ts": signal.ts,
                        "symbol": signal.symbol,
                        "timeframe": signal.timeframe,
                        "side": signal.side,
                        "confidence": signal.ta_conf,
                        "score": signal.ta_signal,
                        "features": json.dumps(signal.indicators),
                        "raw_output": signal.model_dump_json(),
                    },
                )
        SIGNALS_EMITTED_TOTAL.labels(symbol=signal.symbol, side=signal.side).inc()

    async def close(self) -> None:
        await self._redis.aclose()
        await self._engine.dispose()
