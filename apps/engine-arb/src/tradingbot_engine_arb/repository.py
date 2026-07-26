from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker, create_async_engine


def strip_prisma_query_params(database_url: str) -> str:
    parts = urlsplit(database_url)
    query = urlencode(
        [(key, value) for key, value in parse_qsl(parts.query) if key not in {"schema"}]
    )
    return urlunsplit((parts.scheme, parts.netloc, parts.path, query, parts.fragment))


def async_sqlalchemy_url(database_url: str) -> str:
    stripped = strip_prisma_query_params(database_url)
    if stripped.startswith("postgresql://"):
        return stripped.replace("postgresql://", "postgresql+asyncpg://", 1)
    return stripped


class PositionRepository:
    def __init__(self, database_url: str) -> None:
        self._engine: AsyncEngine = create_async_engine(
            async_sqlalchemy_url(database_url),
            pool_pre_ping=True,
        )
        self._session_factory = async_sessionmaker(self._engine, expire_on_commit=False)

    async def live_inventory(self, exchange: str, symbol: str) -> float:
        async with self._session_factory() as session:
            result = await session.execute(
                text(
                    """
                    SELECT COALESCE(SUM(
                        CASE WHEN side = 'long' THEN qty ELSE -qty END
                    ), 0) AS inventory_qty
                    FROM positions
                    WHERE exchange = :exchange
                      AND symbol = :symbol
                      AND mode = 'live'
                      AND status = 'open'
                    """
                ),
                {"exchange": exchange, "symbol": symbol},
            )
        value = result.scalar_one()
        return float(value or 0.0)

    async def close(self) -> None:
        await self._engine.dispose()
