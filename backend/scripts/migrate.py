"""Apply SQL migrations from database/migrations in filename order.

    python scripts/migrate.py            # apply pending migrations
    python scripts/migrate.py --status   # show what is applied / pending
    python scripts/migrate.py --seed     # apply pending, then run database/seed.sql

Each migration runs in its own transaction and is recorded (with a SHA-256
checksum) in bidnet_meta.schema_migrations. A migration that was edited after
being applied is reported as an error instead of being silently re-run.
"""

import argparse
import asyncio
import hashlib
import os
import sys
from pathlib import Path

os.chdir(Path(__file__).resolve().parents[1])  # so pydantic-settings finds backend/.env

from _db import connect  # noqa: E402

DATABASE_DIR = Path(__file__).resolve().parents[2] / "database"
MIGRATIONS_DIR = DATABASE_DIR / "migrations"

TRACKING_DDL = """
create schema if not exists bidnet_meta;
revoke all on schema bidnet_meta from public;
create table if not exists bidnet_meta.schema_migrations (
  filename    text primary key,
  checksum    char(64) not null,
  applied_at  timestamptz not null default now()
);
"""


def _checksum(sql: str) -> str:
    return hashlib.sha256(sql.encode("utf-8")).hexdigest()


async def main(show_status: bool, seed: bool) -> int:
    conn = await connect()
    try:
        await conn.execute(TRACKING_DDL)
        applied = {
            r["filename"]: r["checksum"].strip()
            for r in await conn.fetch("select filename, checksum from bidnet_meta.schema_migrations")
        }
        files = sorted(MIGRATIONS_DIR.glob("*.sql"))

        for path in files:
            sql = path.read_text(encoding="utf-8")
            digest = _checksum(sql)
            if path.name in applied:
                if applied[path.name] != digest:
                    print(f"ERROR  {path.name} changed after it was applied. "
                          "Create a new migration instead of editing an applied one.")
                    return 1
                print(f"ok      {path.name}")
                continue
            if show_status:
                print(f"PENDING {path.name}")
                continue
            async with conn.transaction():
                await conn.execute(sql)
                await conn.execute(
                    "insert into bidnet_meta.schema_migrations (filename, checksum) values ($1, $2)",
                    path.name, digest,
                )
            print(f"APPLIED {path.name}")

        if seed and not show_status:
            async with conn.transaction():
                await conn.execute((DATABASE_DIR / "seed.sql").read_text(encoding="utf-8"))
            print("SEEDED  database/seed.sql")
        return 0
    finally:
        await conn.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--status", action="store_true")
    parser.add_argument("--seed", action="store_true")
    args = parser.parse_args()
    sys.exit(asyncio.run(main(args.status, args.seed)))
