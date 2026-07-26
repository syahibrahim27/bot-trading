from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from tradingbot_engine_ml.inference import evaluate_window
from tradingbot_engine_ml.registry import get_latest
from training.data import database_url_from_env, load_candles


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Evaluate latest registered ML model on candles.")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--exchange", default="binance")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--tf", "--timeframe", dest="timeframe", required=True)
    parser.add_argument("--since", required=True)
    parser.add_argument("--until", required=True)
    parser.add_argument("--model-root", default="models")
    parser.add_argument("--algo", default="xgb")
    parser.add_argument("--output", default="reports/evaluate.csv")
    return parser.parse_args()


def parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


async def evaluate_from_args(args: argparse.Namespace) -> Path:
    candles = await load_candles(
        database_url=database_url_from_env(args.database_url),
        exchange=args.exchange,
        symbol=args.symbol,
        timeframe=args.timeframe,
        since=parse_datetime(args.since),
        until=parse_datetime(args.until),
    )
    model = get_latest(Path(args.model_root), args.symbol, args.timeframe, args.algo)
    rows: list[dict[str, float | str]] = []
    equity = 1.0
    previous_close: float | None = None
    for idx in range(250, len(candles)):
        window = candles.iloc[: idx + 1]
        prediction = evaluate_window(
            window,
            exchange=args.exchange,
            symbol=args.symbol,
            timeframe=args.timeframe,
            model=model,
            confidence_threshold=0.60,
            model_freshness_days=10_000,
        )
        close = float(window["close"].iloc[-1])
        realized_ret = 0.0 if previous_close is None else np.log(close / previous_close)
        equity *= float(1 + prediction.ml_signal * realized_ret)
        previous_close = close
        rows.append(
            {
                "ts": prediction.ts.isoformat(),
                "ml_signal": prediction.ml_signal,
                "ml_conf": prediction.ml_conf,
                "predicted_class": prediction.predicted_class,
                "close": close,
                "equity": equity,
            }
        )
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output, index=False)
    print(f"wrote {output}")
    return output


def main() -> None:
    asyncio.run(evaluate_from_args(parse_args()))


if __name__ == "__main__":
    main()
