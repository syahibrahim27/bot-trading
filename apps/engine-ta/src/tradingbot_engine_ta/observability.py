from __future__ import annotations

import logging
import sys

import structlog
from prometheus_client import Counter, Gauge, Histogram

SIGNALS_EMITTED_TOTAL = Counter(
    "signals_emitted_total",
    "TA signals emitted.",
    ["symbol", "side"],
)
EVAL_LATENCY_MS = Histogram(
    "eval_latency_ms",
    "TA evaluation latency in milliseconds.",
    ["symbol", "timeframe"],
    buckets=(1, 5, 10, 25, 50, 100, 250, 500, 1000),
)
DATAFRAME_SIZE = Gauge(
    "dataframe_size",
    "Rolling dataframe size.",
    ["exchange", "symbol", "timeframe"],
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
