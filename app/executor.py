"""Read-only SQL execution with timeouts and row caps."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

import asyncpg

from app.config import Settings, get_settings


class SqlExecutionError(RuntimeError):
    """Base class for controlled SQL execution failures."""


class NotReadOnlyError(SqlExecutionError):
    """The supplied statement is not a single read-only SELECT/WITH statement."""


class RowCapExceededError(SqlExecutionError):
    """The statement returned more rows than the configured cap."""


class StatementTimeoutError(SqlExecutionError):
    """The statement exceeded its configured timeout."""


def validate_readonly_statement(sql: str) -> str:
    stripped = sql.strip()
    if not stripped:
        raise NotReadOnlyError("empty SQL statement")
    without_final_semicolon = stripped.removesuffix(";")
    if ";" in without_final_semicolon:
        raise NotReadOnlyError("only one SQL statement is allowed")
    first_word = without_final_semicolon.split(None, 1)[0].lower()
    if first_word not in {"select", "with"}:
        raise NotReadOnlyError("only SELECT/WITH statements are allowed")
    return without_final_semicolon


def compiler_dsn(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    return (
        f"postgresql://{settings.pguser}:{settings.pgpassword}"
        f"@{settings.pghost}:{settings.pgport}/{settings.pgdatabase}"
    )


async def fetch_readonly(
    sql: str,
    parameters: Sequence[Any] = (),
    *,
    settings: Settings | None = None,
) -> list[asyncpg.Record]:
    settings = settings or get_settings()
    statement = validate_readonly_statement(sql)
    timeout_seconds = settings.sql_statement_timeout_ms / 1000
    conn = await asyncpg.connect(compiler_dsn(settings))
    try:
        try:
            prepared = await conn.prepare(statement)
            async with conn.transaction():
                cursor = await prepared.cursor(*parameters, timeout=timeout_seconds)
                rows = await cursor.fetch(settings.sql_row_cap + 1, timeout=timeout_seconds)
        except (asyncpg.exceptions.QueryCanceledError, TimeoutError) as exc:
            raise StatementTimeoutError("SQL statement timeout exceeded") from exc
        if len(rows) > settings.sql_row_cap:
            raise RowCapExceededError(f"SQL row cap exceeded: {settings.sql_row_cap}")
        return list(rows)
    finally:
        await conn.close()
