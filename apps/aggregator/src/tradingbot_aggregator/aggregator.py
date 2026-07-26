from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import cast

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine

from tradingbot_aggregator.config import AggregatorSettings, StrategyWeights
from tradingbot_aggregator.repository import async_sqlalchemy_url
from tradingbot_aggregator.schemas import (
    FinalSignal,
    SignalSide,
    StrategyName,
    StrategySignal,
    normalize_symbol,
)

StreamValue = bytes | bytearray | memoryview | str | int | float
StreamFields = dict[StreamValue, StreamValue]


@dataclass
class LastFinalState:
    signal: FinalSignal | None = None
    last_open_at_by_symbol: dict[str, datetime] | None = None

    def __post_init__(self) -> None:
        if self.last_open_at_by_symbol is None:
            self.last_open_at_by_symbol = {}


def parse_strategy_signal(stream: str, fields: dict[str, str]) -> StrategySignal:
    strategy = _strategy_from_stream(stream)
    symbol = fields["symbol"]
    score_key = {
        "ta": "ta_signal",
        "ml": "ml_signal",
        "arb": "score",
        "sentiment": "sentiment_score",
    }[strategy]
    confidence_key = {
        "ta": "ta_conf",
        "ml": "ml_conf",
        "arb": "confidence",
        "sentiment": "sentiment_conf",
    }[strategy]
    side = cast(SignalSide, fields.get("side") or fields.get("predicted_class") or "hold")
    return StrategySignal(
        ts=datetime.fromisoformat(fields["ts"]),
        strategy=strategy,
        symbol=symbol,
        score=float(fields.get(score_key, fields.get("score", "0"))),
        confidence=float(fields.get(confidence_key, fields.get("confidence", "0"))),
        side=side,
        raw=dict(fields),
    )


def aggregate_signals(
    latest: dict[StrategyName, StrategySignal],
    settings: AggregatorSettings,
    *,
    now: datetime | None = None,
    last_state: LastFinalState | None = None,
) -> FinalSignal | None:
    now = now or datetime.now(tz=UTC)
    contributors: dict[StrategyName, float] = {"ta": 0.0, "ml": 0.0, "arb": 0.0, "sentiment": 0.0}
    confidence_terms: list[float] = []
    weights = settings.weights
    for strategy in contributors:
        signal = latest.get(strategy)
        weight = _weight_for(weights, strategy)
        ttl = settings.stale_ttl_seconds.get(strategy, 0)
        if signal is None or (now - signal.ts).total_seconds() > ttl:
            continue
        if _signal_side_blocks_contribution(signal):
            continue
        contributors[strategy] = signal.score
        confidence_terms.append(signal.confidence * abs(weight))
    final_score = sum(
        _weight_for(weights, strategy) * score for strategy, score in contributors.items()
    )
    side: LiteralSide | None
    if final_score >= settings.threshold_buy:
        side = "buy"
    elif final_score <= settings.threshold_sell:
        side = "sell"
    else:
        return None
    if _blocked_by_core_confirmation(latest, side, now, settings):
        return None
    symbol = _symbol_from_latest(latest)
    if symbol is None:
        return None
    if _blocked_by_cooldown(symbol, now, last_state, settings):
        return None
    if _blocked_by_anti_flap(side, final_score, last_state, settings):
        return None
    total_weight = max(sum(abs(value) for value in weights.model_dump().values()), 1e-12)
    confidence = sum(confidence_terms) / total_weight
    return FinalSignal(
        ts=now,
        symbol=symbol,
        side=side,
        final_score=max(-1.0, min(1.0, final_score)),
        confidence=max(0.0, min(1.0, confidence)),
        contributors=contributors,
        reason=_reason(contributors, final_score),
    )


def symbol_allowed(symbol: str, allowed_symbols: Sequence[str]) -> bool:
    if not allowed_symbols:
        return True
    normalized = normalize_symbol(symbol)
    return normalized in {normalize_symbol(item) for item in allowed_symbols}


def side_allowed(side: SignalSide, allowed_sides: Sequence[str]) -> bool:
    return side in set(allowed_sides)


class SignalCache:
    def __init__(self, redis: Redis, settings: AggregatorSettings) -> None:
        self._redis = redis
        self._settings = settings

    async def store(self, signal: StrategySignal) -> None:
        key = f"cache:latest_signal:{signal.symbol}"
        await self._redis.hset(key, signal.strategy, signal.model_dump_json())
        await self._redis.expire(key, max(self._settings.stale_ttl_seconds.values()))

    async def load(self, symbol: str) -> dict[StrategyName, StrategySignal]:
        key = f"cache:latest_signal:{symbol}"
        raw = await self._redis.hgetall(key)
        result: dict[StrategyName, StrategySignal] = {}
        for strategy, payload in raw.items():
            result[cast(StrategyName, strategy)] = StrategySignal.model_validate_json(payload)
        return result


class FinalSignalPublisher:
    def __init__(self, redis: Redis, engine: AsyncEngine, stream: str, maxlen: int) -> None:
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
    ) -> FinalSignalPublisher:
        return cls(
            Redis.from_url(redis_url, decode_responses=True),
            create_async_engine(async_sqlalchemy_url(database_url), pool_pre_ping=True),
            stream,
            maxlen,
        )

    async def publish(self, signal: FinalSignal) -> None:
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
                            :ts, 'final', :symbol, '1m', :side, :confidence,
                            :score, CAST(:features AS jsonb), CAST(:raw_output AS jsonb)
                        )
                        """
                    ),
                    {
                        "ts": signal.ts,
                        "symbol": signal.symbol,
                        "side": signal.side,
                        "confidence": signal.confidence,
                        "score": signal.final_score,
                        "features": json.dumps(signal.contributors),
                        "raw_output": signal.model_dump_json(),
                    },
                )

    async def close(self) -> None:
        await self._redis.aclose()
        await self._engine.dispose()


LiteralSide = SignalSide


def _strategy_from_stream(stream: str) -> StrategyName:
    if stream.endswith(":ta"):
        return "ta"
    if stream.endswith(":ml"):
        return "ml"
    if stream.endswith(":arb"):
        return "arb"
    if stream.endswith(":sentiment"):
        return "sentiment"
    raise ValueError(f"unknown signal stream: {stream}")


def _weight_for(weights: StrategyWeights, strategy: StrategyName) -> float:
    return float(getattr(weights, strategy))


def _symbol_from_latest(latest: dict[StrategyName, StrategySignal]) -> str | None:
    for signal in latest.values():
        return signal.symbol
    return None


def _reason(contributors: dict[StrategyName, float], final_score: float) -> str:
    parts = ", ".join(f"{strategy}={score:.2f}" for strategy, score in contributors.items())
    return f"final_score={final_score:.3f}; {parts}"


def _signal_side_blocks_contribution(signal: StrategySignal) -> bool:
    if signal.side == "hold":
        return True
    if signal.side == "buy":
        return signal.score <= 0
    return signal.score >= 0


def _blocked_by_cooldown(
    symbol: str,
    now: datetime,
    last_state: LastFinalState | None,
    settings: AggregatorSettings,
) -> bool:
    if last_state is None or last_state.last_open_at_by_symbol is None:
        return False
    last_open = last_state.last_open_at_by_symbol.get(symbol)
    return (
        last_open is not None
        and (now - last_open).total_seconds() < settings.post_open_cooldown_seconds
    )


def _blocked_by_anti_flap(
    side: SignalSide,
    score: float,
    last_state: LastFinalState | None,
    settings: AggregatorSettings,
) -> bool:
    if last_state is None or last_state.signal is None:
        return False
    previous = last_state.signal
    if previous.side == side:
        return False
    age = (datetime.now(tz=UTC) - previous.ts).total_seconds()
    if age > settings.anti_flap_seconds:
        return False
    threshold = settings.threshold_buy if side == "buy" else abs(settings.threshold_sell)
    return abs(score) < threshold * settings.anti_flap_multiplier


def _blocked_by_core_confirmation(
    latest: dict[StrategyName, StrategySignal],
    side: SignalSide,
    now: datetime,
    settings: AggregatorSettings,
) -> bool:
    if not settings.require_core_confirmation:
        return False
    for strategy in settings.core_confirmation_strategies:
        signal = latest.get(strategy)
        ttl = settings.stale_ttl_seconds.get(strategy, 0)
        if signal is None or (now - signal.ts).total_seconds() > ttl:
            return True
        if signal.side != side:
            return True
        if signal.confidence < settings.core_min_confidence:
            return True
        if abs(signal.score) < settings.core_min_abs_score:
            return True
        if _signal_side_blocks_contribution(signal):
            return True
    return False
