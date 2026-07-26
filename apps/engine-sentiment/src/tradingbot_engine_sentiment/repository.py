from __future__ import annotations

from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit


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
