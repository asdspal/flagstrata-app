#!/usr/bin/env python3
"""Install the canonical events view and configure the compiler role password."""

from __future__ import annotations

import asyncio
import os
from pathlib import Path

import asyncpg

ROOT = Path(__file__).resolve().parents[1]
ENV_PATH = ROOT / ".env"
SQL_PATH = ROOT / "compose" / "events_view.sql"


def read_env() -> dict[str, str]:
    values: dict[str, str] = {}
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value
    values.update({key: value for key, value in os.environ.items() if key.isupper()})
    return values


def quote_literal(value: str) -> str:
    return "'" + value.replace("'", "''") + "'"


async def install() -> None:
    env = read_env()
    postgres_password = env["POSTGRES_PASSWORD"]
    role_password = env["PGPASSWORD"]
    host = env.get("PGHOST", "localhost")
    port = int(env.get("PGPORT", "5432"))
    database = env.get("PGDATABASE", "flagsmith")
    role = env.get("COMPILER_DB_ROLE", "flagstrata_reader")
    conn = await asyncpg.connect(
        host=host,
        port=port,
        database=database,
        user="postgres",
        password=postgres_password,
    )
    try:
        await conn.execute(SQL_PATH.read_text(encoding="utf-8"))
        if role != "flagstrata_reader":
            raise ValueError("COMPILER_DB_ROLE must remain flagstrata_reader in M0")
        await conn.execute(f"ALTER ROLE flagstrata_reader LOGIN PASSWORD {quote_literal(role_password)}")
    finally:
        await conn.close()


def main() -> int:
    asyncio.run(install())
    print("canonical events view and read-only compiler role installed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
