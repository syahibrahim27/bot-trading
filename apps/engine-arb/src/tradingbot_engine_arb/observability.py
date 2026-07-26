from __future__ import annotations

import logging
import sys

import structlog
from prometheus_client import Counter, Gauge, Histogram

ARB_OPPORTUNITIES_TOTAL = Counter(
    "arb_opportunities_total",
    "Arbitrage opportunities detected.",
    ["kind"],
)
MAX_SPREAD_SEEN = Gauge(
    "arb_max_spread_seen",
    "Maximum spread seen by symbol.",
    ["symbol"],
)
SIGNALS_EMITTED_TOTAL = Counter(
    "arb_signals_emitted_total",
    "Arbitrage/MM signals emitted.",
    ["kind", "symbol"],
)
EVAL_LATENCY_MS = Histogram(
    "arb_eval_latency_ms",
    "Arbitrage evaluation latency in milliseconds.",
    ["symbol"],
    buckets=(0.25, 0.5, 1, 2, 5, 10, 25, 50, 100),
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
