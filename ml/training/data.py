from __future__ import annotations

import os
from datetime import datetime

import pandas as pd

from tradingbot_engine_ml.repository import CandleRepository, candles_to_frame
from tradingbot_engine_ml.schemas import ExchangeName, TimeframeName


def database_url_from_env(value: str | None = None) -> str:
    if value:
        return value
    database_url = os.getenv("DATABASE_URL")
    if database_url is None:
        raise RuntimeError("DATABASE_URL is required")
    return database_url


async def load_candles(
    *,
    database_url: str,
    exchange: ExchangeName,
    symbol: str,
    timeframe: TimeframeName,
    since: datetime,
    until: datetime,
) -> pd.DataFrame:
    repository = CandleRepository(database_url)
    try:
        candles = await repository.load_range(exchange, symbol, timeframe, since, until)
    finally:
        await repository.close()
    frame = candles_to_frame(candles)
    if frame.empty:
        raise RuntimeError(f"no candles found for {exchange} {symbol} {timeframe}")
    return frame
