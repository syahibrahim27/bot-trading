from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import f1_score

from tradingbot_engine_ml.features import build_features, clean_training_frame
from tradingbot_engine_ml.labels import triple_barrier_labels
from tradingbot_engine_ml.model_xgb import INDEX_TO_LABEL, train_xgb
from training.data import database_url_from_env, load_candles


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run walk-forward validation for XGBoost.")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--exchange", default="binance")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--tf", "--timeframe", dest="timeframe", required=True)
    parser.add_argument("--since", required=True)
    parser.add_argument("--until", required=True)
    parser.add_argument("--train-size", type=int, default=2000)
    parser.add_argument("--test-size", type=int, default=500)
    parser.add_argument("--output", default="reports/walk_forward.csv")
    return parser.parse_args()


def parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


async def walk_forward_from_args(args: argparse.Namespace) -> Path:
    candles = await load_candles(
        database_url=database_url_from_env(args.database_url),
        exchange=args.exchange,
        symbol=args.symbol,
        timeframe=args.timeframe,
        since=parse_datetime(args.since),
        until=parse_datetime(args.until),
    )
    x, y = clean_training_frame(build_features(candles), triple_barrier_labels(candles))
    rows: list[dict[str, float | int | str]] = []
    start = 0
    fold = 1
    while start + args.train_size + args.test_size <= len(x):
        train_slice = slice(start, start + args.train_size)
        test_slice = slice(start + args.train_size, start + args.train_size + args.test_size)
        result = train_xgb(x.iloc[train_slice], y.iloc[train_slice])
        probabilities = result.estimator.predict_proba(x.iloc[test_slice])
        predictions = pd.Series(np.argmax(probabilities, axis=1), index=y.iloc[test_slice].index)
        decoded = predictions.map(INDEX_TO_LABEL)
        rows.append(
            {
                "fold": fold,
                "train_start": str(x.index[train_slice.start]),
                "train_end": str(x.index[train_slice.stop - 1]),
                "test_start": str(x.index[test_slice.start]),
                "test_end": str(x.index[test_slice.stop - 1]),
                "f1_macro": float(f1_score(y.iloc[test_slice], decoded, average="macro")),
                "rows_train": args.train_size,
                "rows_test": args.test_size,
            }
        )
        start += args.test_size
        fold += 1
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(rows).to_csv(output, index=False)
    print(f"wrote {output}")
    return output


def main() -> None:
    asyncio.run(walk_forward_from_args(parse_args()))


if __name__ == "__main__":
    main()
