from __future__ import annotations

from collections import OrderedDict
from collections.abc import Iterable
from dataclasses import dataclass

import pandas as pd

from tradingbot_engine_ta.observability import DATAFRAME_SIZE
from tradingbot_engine_ta.schemas import Candle, ExchangeName, TimeframeName


@dataclass(frozen=True)
class MarketKey:
    exchange: ExchangeName
    symbol: str
    timeframe: TimeframeName

    @property
    def redis_stream(self) -> str:
        return f"md:{self.exchange}:{self.symbol}:candle:{self.timeframe}"


class RollingWindowStore:
    def __init__(self, max_rows: int) -> None:
        self._max_rows = max_rows
        self._frames: dict[MarketKey, pd.DataFrame] = {}

    def load(self, key: MarketKey, candles: Iterable[Candle]) -> None:
        self._frames[key] = self._to_frame(candles)
        self._record_size(key)

    def append(self, key: MarketKey, candle: Candle) -> pd.DataFrame:
        existing = self._frames.get(key, pd.DataFrame())
        row = self._to_frame([candle])
        frame = pd.concat([existing, row])
        frame = frame[~frame.index.duplicated(keep="last")].sort_index().tail(self._max_rows)
        self._frames[key] = frame
        self._record_size(key)
        return frame

    def get(self, key: MarketKey) -> pd.DataFrame:
        return self._frames.get(key, pd.DataFrame()).copy()

    def _record_size(self, key: MarketKey) -> None:
        DATAFRAME_SIZE.labels(
            exchange=key.exchange,
            symbol=key.symbol,
            timeframe=key.timeframe,
        ).set(len(self._frames.get(key, pd.DataFrame())))

    def _to_frame(self, candles: Iterable[Candle]) -> pd.DataFrame:
        rows: OrderedDict[pd.Timestamp, dict[str, float]] = OrderedDict()
        for candle in candles:
            rows[pd.Timestamp(candle.open_time)] = {
                "open": float(candle.open),
                "high": float(candle.high),
                "low": float(candle.low),
                "close": float(candle.close),
                "volume": float(candle.volume),
                "quote_volume": float(candle.quote_volume),
                "trades_count": float(candle.trades_count),
            }
        if not rows:
            return pd.DataFrame(
                columns=["open", "high", "low", "close", "volume", "quote_volume", "trades_count"]
            )
        frame = pd.DataFrame.from_dict(rows, orient="index")
        frame.index.name = "open_time"
        return frame.tail(self._max_rows)
