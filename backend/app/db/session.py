"""Async SQLAlchemy engine and per-request sessions.

The engine is created at application startup (lifespan) rather than at import
time, so tests and tooling can import the app without a live database.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import Request
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine

from app.core.config import Settings


def create_engine(settings: Settings) -> AsyncEngine:
    return create_async_engine(
        settings.database_url.get_secret_value(),
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_pre_ping=True,
        pool_recycle=1800,
        # Never put bound parameters (ciphertexts, commitments, emails...) into
        # exception messages, which may end up in logs.
        hide_parameters=True,
        # Supabase requires TLS. Timeouts keep requests from hanging forever.
        connect_args={"ssl": "require", "timeout": 10, "command_timeout": 15},
    )


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False, autoflush=False)


async def get_session(request: Request) -> AsyncIterator[AsyncSession]:
    """FastAPI dependency: one session per request (shared by all dependencies).

    Reads run in SQLAlchemy's auto-begun transaction and are rolled back when
    the session closes. Writes must go through `unit_of_work` so they commit
    atomically or not at all.
    """
    factory: async_sessionmaker[AsyncSession] = request.app.state.session_factory
    async with factory() as session:
        yield session


@asynccontextmanager
async def unit_of_work(session: AsyncSession) -> AsyncIterator[AsyncSession]:
    """Commit everything done inside the block, or roll it all back on error."""
    try:
        yield session
        await session.commit()
    except BaseException:
        await session.rollback()
        raise
