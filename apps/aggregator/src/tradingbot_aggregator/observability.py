from __future__ import annotations

import logging
import sys

import structlog
from prometheus_client import Counter, Gauge

SIGNALS_AGGREGATED_TOTAL = Counter("signals_aggregated_total", "Final signals aggregated.")
SIGNALS_REJECTED_TOTAL = Counter(
    "signals_rejected_total",
    "Final signals rejected by risk manager.",
    ["reason"],
)
ORDERS_SUBMITTED_TOTAL = Counter(
    "orders_submitted_total",
    "Orders submitted.",
    ["exchange", "side", "mode"],
)
FILLS_TOTAL = Counter("fills_total", "Order fills.", ["symbol", "mode"])
PNL_REALTIME_GAUGE = Gauge("pnl_realtime_gauge", "Realtime PnL.", ["symbol", "mode"])
EQUITY_GAUGE = Gauge("equity_gauge", "Current equity.", ["mode"])
DRAWDOWN_GAUGE = Gauge("drawdown_gauge", "Current drawdown.", ["mode"])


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
