"""Shared helper for operational scripts: a raw asyncpg connection from backend/.env."""

import sys
from pathlib import Path

import asyncpg

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402


async def connect() -> asyncpg.Connection:
    url = get_settings().database_url.get_secret_value().replace(
        "postgresql+asyncpg://", "postgresql://", 1
    )
    return await asyncpg.connect(url, ssl="require", timeout=15)
