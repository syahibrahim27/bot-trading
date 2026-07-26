from __future__ import annotations

import argparse
import asyncio
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import mlflow

from tradingbot_engine_ml.features import build_features, clean_training_frame
from tradingbot_engine_ml.labels import triple_barrier_labels
from tradingbot_engine_ml.model_xgb import train_xgb, tune_xgb
from tradingbot_engine_ml.registry import next_version, register_model
from tradingbot_engine_ml.schemas import ModelMetadata
from training.data import database_url_from_env, load_candles


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train XGBoost triple-barrier classifier.")
    parser.add_argument("--database-url", default=None)
    parser.add_argument("--exchange", default="binance")
    parser.add_argument("--symbol", required=True)
    parser.add_argument("--tf", "--timeframe", dest="timeframe", required=True)
    parser.add_argument("--since", required=True, help="ISO timestamp")
    parser.add_argument("--until", required=True, help="ISO timestamp")
    parser.add_argument("--model-root", default="models")
    parser.add_argument("--mlflow-uri", default="mlruns")
    parser.add_argument("--horizon", type=int, default=12)
    parser.add_argument("--take-profit-atr", type=float, default=2.0)
    parser.add_argument("--stop-loss-atr", type=float, default=1.0)
    parser.add_argument("--optuna-trials", type=int, default=0)
    parser.add_argument("--seed", type=int, default=42)
    return parser.parse_args()


def parse_datetime(value: str) -> datetime:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


async def train_from_args(args: argparse.Namespace) -> Path:
    database_url = database_url_from_env(args.database_url)
    exchange = args.exchange
    timeframe = args.timeframe
    candles = await load_candles(
        database_url=database_url,
        exchange=exchange,
        symbol=args.symbol,
        timeframe=timeframe,
        since=parse_datetime(args.since),
        until=parse_datetime(args.until),
    )
    features = build_features(candles)
    labels = triple_barrier_labels(
        candles,
        horizon=args.horizon,
        take_profit_atr=args.take_profit_atr,
        stop_loss_atr=args.stop_loss_atr,
    )
    x, y = clean_training_frame(features, labels)
    if len(x) < 100:
        raise RuntimeError(f"not enough labeled rows for training: {len(x)}")

    params: dict[str, Any] | None = None
    if args.optuna_trials > 0:
        params = tune_xgb(x, y, trials=args.optuna_trials, seed=args.seed)

    mlflow.set_tracking_uri(str(args.mlflow_uri))
    mlflow.set_experiment("engine-ml-xgb")
    with mlflow.start_run() as run:
        result = train_xgb(x, y, seed=args.seed, params=params)
        version = next_version(Path(args.model_root), args.symbol, timeframe, "xgb")
        metadata = ModelMetadata(
            symbol=args.symbol,
            timeframe=timeframe,
            algo="xgb",
            version=version,
            trained_at=datetime.now(tz=UTC),
            feature_list=result.feature_list,
            metrics={**result.metrics, "rows": float(len(x))},
        )
        model_path = register_model(Path(args.model_root), result.estimator, metadata)
        if params:
            mlflow.log_params(params)
        mlflow.log_metrics(metadata.metrics)
        mlflow.log_artifact(str(model_path / "metadata.json"))
        mlflow.log_param("model_version", version)
        mlflow.log_param("symbol", args.symbol)
        mlflow.log_param("timeframe", timeframe)
        print(f"registered {model_path} mlflow_run={run.info.run_id}")
        return model_path


def main() -> None:
    asyncio.run(train_from_args(parse_args()))


if __name__ == "__main__":
    main()
