from __future__ import annotations

import argparse
import asyncio
from datetime import datetime
from typing import cast

from tradingbot_engine_ta.config import EngineConfig
from tradingbot_engine_ta.repository import CandleRepository, candles_to_frame
from tradingbot_engine_ta.schemas import ExchangeName, TimeframeName
from tradingbot_engine_ta.strategy import backtest


async def run_backtest(args: argparse.Namespace) -> None:
    config = EngineConfig()
    repository = CandleRepository(config.database_url)
    try:
        candles = await repository.load_range(
            cast(ExchangeName, args.exchange),
            str(args.symbol),
            cast(TimeframeName, args.timeframe),
            datetime.fromisoformat(args.start),
            datetime.fromisoformat(args.end),
        )
        result = backtest(candles_to_frame(candles))
        print(result.tail(20).to_string(index=False))
    finally:
        await repository.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--exchange", default="binance", choices=["binance", "bybit", "okx"])
    parser.add_argument("--symbol", default="BTCUSDT")
    parser.add_argument("--timeframe", default="1m", choices=["1m", "5m", "15m", "1h", "4h", "1d"])
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    args = parser.parse_args()
    asyncio.run(run_backtest(args))


if __name__ == "__main__":
    main()
