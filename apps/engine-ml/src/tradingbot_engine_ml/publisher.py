from __future__ import annotations

import json
from typing import Protocol, TypeAlias, cast

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from tradingbot_engine_ml.observability import PREDICTIONS_EMITTED_TOTAL
from tradingbot_engine_ml.repository import async_sqlalchemy_url
from tradingbot_engine_ml.schemas import MLPrediction

StreamValue: TypeAlias = bytes | bytearray | memoryview | str | int | float
StreamFields: TypeAlias = dict[StreamValue, StreamValue]


class PredictionSink(Protocol):
    async def publish(self, prediction: MLPrediction) -> None:
        raise NotImplementedError

    async def close(self) -> None:
        raise NotImplementedError


class PredictionPublisher:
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
    ) -> PredictionPublisher:
        return cls(
            Redis.from_url(redis_url, decode_responses=True),
            create_async_engine(async_sqlalchemy_url(database_url), pool_pre_ping=True),
            stream,
            maxlen,
        )

    async def publish(self, prediction: MLPrediction) -> None:
        await self._redis.xadd(
            self._stream,
            cast(StreamFields, prediction.redis_fields()),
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
                            :ts, 'ml', :symbol, :timeframe, :side, :confidence,
                            :score, CAST(:features AS jsonb), CAST(:raw_output AS jsonb)
                        )
                        """
                    ),
                    {
                        "ts": prediction.ts,
                        "symbol": prediction.symbol,
                        "timeframe": prediction.timeframe,
                        "side": prediction.predicted_class,
                        "confidence": prediction.ml_conf,
                        "score": prediction.ml_signal,
                        "features": json.dumps(prediction.features),
                        "raw_output": prediction.model_dump_json(),
                    },
                )
        PREDICTIONS_EMITTED_TOTAL.labels(
            symbol=prediction.symbol,
            side=prediction.predicted_class,
        ).inc()

    async def close(self) -> None:
        await self._redis.aclose()
        await self._engine.dispose()
