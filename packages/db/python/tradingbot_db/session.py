from __future__ import annotations

import os

from sqlalchemy import Engine, create_engine
from sqlalchemy.engine import URL, make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import Session, sessionmaker


def database_url_from_env() -> str:
    database_url = os.getenv("DATABASE_URL")
    if not database_url:
        raise RuntimeError("DATABASE_URL is required")
    return database_url


def _replace_driver(database_url: str, driver: str) -> str:
    url: URL = make_url(database_url).difference_update_query(["schema"])
    if url.drivername.startswith("postgresql"):
        return url.set(drivername=driver).render_as_string(hide_password=False)
    return database_url


def sync_database_url(database_url: str | None = None) -> str:
    return _replace_driver(database_url or database_url_from_env(), "postgresql+psycopg")


def async_database_url(database_url: str | None = None) -> str:
    return _replace_driver(database_url or database_url_from_env(), "postgresql+asyncpg")


def create_sync_engine_from_env(database_url: str | None = None, echo: bool = False) -> Engine:
    return create_engine(sync_database_url(database_url), echo=echo, pool_pre_ping=True)


def create_async_engine_from_env(
    database_url: str | None = None,
    echo: bool = False,
) -> AsyncEngine:
    return create_async_engine(async_database_url(database_url), echo=echo, pool_pre_ping=True)


def create_sync_session_factory(
    database_url: str | None = None,
    echo: bool = False,
) -> sessionmaker[Session]:
    return sessionmaker(
        bind=create_sync_engine_from_env(database_url, echo=echo),
        expire_on_commit=False,
    )


def create_async_session_factory(
    database_url: str | None = None,
    echo: bool = False,
) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(
        bind=create_async_engine_from_env(database_url, echo=echo),
        expire_on_commit=False,
    )
