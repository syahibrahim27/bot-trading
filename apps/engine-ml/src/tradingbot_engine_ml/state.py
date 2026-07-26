from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

import pandas as pd

from tradingbot_engine_ml.observability import DATAFRAME_SIZE
from tradingbot_engine_ml.repository import candles_to_frame
from tradingbot_engine_ml.schemas import CandleRow, ExchangeName, TimeframeName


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

    def load(self, key: MarketKey, candles: Iterable[CandleRow]) -> None:
        self._frames[key] = candles_to_frame(candles).tail(self._max_rows)
        self._record_size(key)

    def append(self, key: MarketKey, candle: CandleRow) -> pd.DataFrame:
        existing = self._frames.get(key, pd.DataFrame())
        frame = pd.concat([existing, candles_to_frame([candle])])
        frame = frame[~frame.index.duplicated(keep="last")].sort_index().tail(self._max_rows)
        self._frames[key] = frame
        self._record_size(key)
        return frame.copy()

    def get(self, key: MarketKey) -> pd.DataFrame:
        return self._frames.get(key, pd.DataFrame()).copy()

    def _record_size(self, key: MarketKey) -> None:
        DATAFRAME_SIZE.labels(
            exchange=key.exchange,
            symbol=key.symbol,
            timeframe=key.timeframe,
        ).set(len(self._frames.get(key, pd.DataFrame())))
