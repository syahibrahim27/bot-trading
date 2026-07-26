from __future__ import annotations

import sys
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

from tradingbot_db.models import Candle, Exchange, Timeframe
from tradingbot_db.session import create_sync_session_factory


def parse_timeframe(value: str) -> Timeframe:
    for timeframe in Timeframe:
        if timeframe.value == value:
            return timeframe
    raise ValueError(f"unsupported timeframe: {value}")


def main() -> None:
    exchange = Exchange(sys.argv[1])
    symbol = sys.argv[2]
    timeframe = parse_timeframe(sys.argv[3])
    open_time = datetime.fromisoformat(sys.argv[4].replace("Z", "+00:00")).astimezone(
        ZoneInfo("UTC")
    )

    session_factory = create_sync_session_factory()
    with session_factory() as session:
        session.merge(
            Candle(
                exchange=exchange,
                symbol=symbol,
                timeframe=timeframe,
                open_time=open_time,
                close_time=open_time + timedelta(minutes=1),
                open=Decimal("42000"),
                high=Decimal("43100"),
                low=Decimal("41900"),
                close=Decimal("43000"),
                volume=Decimal("12.5"),
                quote_volume=Decimal("537500"),
                trades_count=42,
            )
        )
        session.commit()


if __name__ == "__main__":
    main()
