from __future__ import annotations

import logging
import sys

import structlog
from prometheus_client import Counter, Gauge, Histogram

PREDICTIONS_EMITTED_TOTAL = Counter(
    "ml_predictions_emitted_total",
    "ML predictions emitted.",
    ["symbol", "side"],
)
INFERENCE_LATENCY_MS = Histogram(
    "ml_inference_latency_ms",
    "ML inference latency in milliseconds.",
    ["symbol", "timeframe"],
    buckets=(1, 5, 10, 25, 50, 100, 250, 500, 1000),
)
DATAFRAME_SIZE = Gauge(
    "ml_dataframe_size",
    "Rolling ML feature dataframe size.",
    ["exchange", "symbol", "timeframe"],
)
MODEL_STALENESS_DAYS = Gauge(
    "ml_model_staleness_days",
    "Age of the loaded ML model in days.",
    ["symbol", "timeframe", "algo", "version"],
)
DRIFT_PSI = Gauge(
    "ml_feature_psi",
    "Population stability index for ML features.",
    ["symbol", "timeframe", "feature"],
)


def configure_logging(log_level: str) -> None:
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=log_level.upper())
    level = logging.getLevelName(log_level.upper())
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            level if isinstance(level, int) else logging.INFO
        ),
        cache_logger_on_first_use=True,
    )
