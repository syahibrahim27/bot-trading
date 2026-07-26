from __future__ import annotations

import logging
import sys

import structlog
from prometheus_client import Counter, Histogram

MSG_RECEIVED_TOTAL = Counter(
    "msg_received_total",
    "Market data messages received.",
    ["exchange", "stream"],
)
LAG_MS = Histogram(
    "lag_ms",
    "Exchange event timestamp to local processing lag.",
    ["exchange", "stream"],
    buckets=(1, 5, 10, 25, 50, 100, 250, 500, 1000, 5000),
)
RECONNECT_TOTAL = Counter(
    "reconnect_total",
    "Exchange stream reconnects.",
    ["exchange", "stream"],
)
GAP_DETECTED_TOTAL = Counter(
    "gap_detected_total",
    "Detected closed-candle gaps.",
    ["exchange", "symbol", "timeframe"],
)
BACKFILL_ROWS_TOTAL = Counter(
    "backfill_rows_total",
    "Historical candle rows backfilled.",
    ["exchange", "symbol", "timeframe"],
)
DB_INSERT_LATENCY_MS = Histogram(
    "db_insert_latency_ms",
    "TimescaleDB batch insert latency.",
    ["table"],
    buckets=(1, 5, 10, 25, 50, 100, 250, 500, 1000, 5000),
)


def configure_logging(log_level: str) -> None:
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=log_level.upper())
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.JSONRenderer(),
        ],
        wrapper_class=structlog.make_filtering_bound_logger(
            logging.getLevelName(log_level.upper())
            if isinstance(logging.getLevelName(log_level.upper()), int)
            else logging.INFO
        ),
        cache_logger_on_first_use=True,
    )
