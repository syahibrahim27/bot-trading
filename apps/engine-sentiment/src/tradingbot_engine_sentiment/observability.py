from __future__ import annotations

import logging
import sys

import structlog
from prometheus_client import Counter, Histogram

ITEMS_FETCHED_TOTAL = Counter(
    "sentiment_items_fetched_total",
    "Normalized sentiment items fetched.",
    ["source"],
)
ITEMS_SCORED_TOTAL = Counter(
    "sentiment_items_scored_total",
    "Sentiment items scored.",
    ["source"],
)
SIGNALS_EMITTED_TOTAL = Counter(
    "sentiment_signals_emitted_total",
    "Sentiment signals emitted.",
    ["symbol", "side"],
)
SOURCE_LATENCY_MS = Histogram(
    "sentiment_source_latency_ms",
    "Sentiment source polling latency in milliseconds.",
    ["source"],
    buckets=(10, 25, 50, 100, 250, 500, 1000, 2500, 5000, 10000),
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
