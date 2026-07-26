from __future__ import annotations

import json
from typing import Protocol, TypeAlias, cast

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from tradingbot_engine_sentiment.observability import SIGNALS_EMITTED_TOTAL
from tradingbot_engine_sentiment.repository import async_sqlalchemy_url
from tradingbot_engine_sentiment.schemas import SentimentSignal, TimeframeName

StreamValue: TypeAlias = bytes | bytearray | memoryview | str | int | float
StreamFields: TypeAlias = dict[StreamValue, StreamValue]


class SignalSink(Protocol):
    async def publish(self, signal: SentimentSignal) -> None:
        raise NotImplementedError

    async def close(self) -> None:
        raise NotImplementedError


class SentimentPublisher:
    def __init__(
        self,
        redis: Redis,
        engine: AsyncEngine,
        stream: str,
        maxlen: int,
        timeframe: TimeframeName,
    ) -> None:
        self._redis = redis
        self._engine = engine
        self._session_factory = async_sessionmaker(engine, expire_on_commit=False)
        self._stream = stream
        self._maxlen = maxlen
        self._timeframe = timeframe

    @classmethod
    def create(
        cls,
        redis_url: str,
        database_url: str,
        stream: str,
        maxlen: int,
        timeframe: TimeframeName,
    ) -> SentimentPublisher:
        return cls(
            Redis.from_url(redis_url, decode_responses=True),
            create_async_engine(async_sqlalchemy_url(database_url), pool_pre_ping=True),
            stream,
            maxlen,
            timeframe,
        )

    async def publish(self, signal: SentimentSignal) -> None:
        await self._redis.xadd(
            self._stream,
            cast(StreamFields, signal.redis_fields()),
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
                            :ts, 'sentiment', :symbol, :timeframe, :side, :confidence,
                            :score, CAST(:features AS jsonb), CAST(:raw_output AS jsonb)
                        )
                        """
                    ),
                    {
                        "ts": signal.ts,
                        "symbol": signal.symbol,
                        "timeframe": self._timeframe,
                        "side": signal.side,
                        "confidence": signal.sentiment_conf,
                        "score": signal.sentiment_score,
                        "features": json.dumps(
                            {
                                "sources": signal.sources,
                                "item_count": signal.item_count,
                                "top_items": signal.top_items,
                            }
                        ),
                        "raw_output": signal.model_dump_json(),
                    },
                )
        SIGNALS_EMITTED_TOTAL.labels(symbol=signal.symbol, side=signal.side).inc()

    async def close(self) -> None:
        await self._redis.aclose()
        await self._engine.dispose()
