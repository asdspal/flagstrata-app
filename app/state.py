"""FlagStrata product-state persistence in PostgreSQL."""

from __future__ import annotations

import json
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

import asyncpg

from app.config import Settings, get_settings

_SCHEMA_READY = False

DDL = [
    """
    CREATE TABLE IF NOT EXISTS cohort_question (
        id BIGSERIAL PRIMARY KEY,
        environment_key TEXT NOT NULL,
        feature_name TEXT NOT NULL,
        question_text TEXT NOT NULL,
        session_identity TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS semantic_plan (
        id BIGSERIAL PRIMARY KEY,
        question_id BIGINT NOT NULL REFERENCES cohort_question(id),
        environment_key TEXT NOT NULL,
        schema_version TEXT NOT NULL,
        plan_json TEXT NOT NULL,
        operators_json TEXT NOT NULL,
        validator_verdict TEXT NOT NULL CHECK (validator_verdict IN ('accepted', 'refused')),
        refusal_reason TEXT,
        created_at TIMESTAMPTZ NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS compiled_query (
        id BIGSERIAL PRIMARY KEY,
        plan_id BIGINT NOT NULL REFERENCES semantic_plan(id),
        environment_key TEXT NOT NULL,
        dialect TEXT NOT NULL CHECK (dialect IN ('postgresql')),
        sql_text TEXT NOT NULL,
        sql_sha256 TEXT NOT NULL,
        emitter_version TEXT NOT NULL,
        created_at TIMESTAMPTZ NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS oracle_question (
        id BIGSERIAL PRIMARY KEY,
        family TEXT NOT NULL,
        question_text TEXT NOT NULL,
        reference_sql TEXT NOT NULL,
        expected_kind TEXT NOT NULL CHECK (expected_kind IN ('number', 'refusal')),
        tolerance_abs DOUBLE PRECISION,
        tolerance_rel DOUBLE PRECISION,
        held_back INTEGER NOT NULL DEFAULT 0 CHECK (held_back IN (0, 1)),
        validated_at TIMESTAMPTZ,
        validated_answer DOUBLE PRECISION,
        validation_status TEXT CHECK (validation_status IN ('pending', 'ok', 'broken'))
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS session_run (
        id BIGSERIAL PRIMARY KEY,
        identity_key TEXT NOT NULL,
        environment_key TEXT NOT NULL,
        arm TEXT NOT NULL CHECK (arm IN ('control', 'variant', 'refused', 'error')),
        question_id BIGINT REFERENCES cohort_question(id),
        plan_id BIGINT REFERENCES semantic_plan(id),
        compiled_query_id BIGINT REFERENCES compiled_query(id),
        oracle_question_id BIGINT REFERENCES oracle_question(id),
        verdict TEXT CHECK (verdict IN ('correct', 'incorrect', 'refused_correct', 'refused_wrong', 'error')),
        retry_count INTEGER NOT NULL DEFAULT 0,
        latency_ms INTEGER,
        model_id TEXT,
        prompt_tokens INTEGER,
        completion_tokens INTEGER,
        started_at TIMESTAMPTZ NOT NULL,
        ended_at TIMESTAMPTZ
    )
    """,
    "CREATE INDEX IF NOT EXISTS idx_cohort_question_env_created ON cohort_question (environment_key, created_at)",
    "CREATE INDEX IF NOT EXISTS idx_semantic_plan_question ON semantic_plan (question_id)",
    "CREATE INDEX IF NOT EXISTS idx_compiled_query_plan ON compiled_query (plan_id)",
    "CREATE INDEX IF NOT EXISTS idx_session_run_identity ON session_run (identity_key, started_at)",
    "CREATE INDEX IF NOT EXISTS idx_session_run_arm ON session_run (arm, verdict)",
    "CREATE INDEX IF NOT EXISTS idx_oracle_question_family ON oracle_question (family, held_back)",
]


def state_dsn(settings: Settings | None = None) -> str:
    settings = settings or get_settings()
    return (
        f"postgresql://{settings.postgres_user}:{settings.postgres_password}"
        f"@{settings.pghost}:{settings.pgport}/{settings.pgdatabase}"
    )


async def ensure_product_schema(settings: Settings | None = None) -> None:
    global _SCHEMA_READY
    if _SCHEMA_READY:
        return
    conn = await asyncpg.connect(state_dsn(settings))
    try:
        for statement in DDL:
            await conn.execute(statement)
    finally:
        await conn.close()
    _SCHEMA_READY = True


async def state_fetch(sql: str, parameters: Sequence[Any] = (), *, settings: Settings | None = None) -> list[asyncpg.Record]:
    await ensure_product_schema(settings)
    conn = await asyncpg.connect(state_dsn(settings))
    try:
        return list(await conn.fetch(sql, *parameters))
    finally:
        await conn.close()


async def state_fetchrow(sql: str, parameters: Sequence[Any] = (), *, settings: Settings | None = None) -> asyncpg.Record | None:
    rows = await state_fetch(sql, parameters, settings=settings)
    return rows[0] if rows else None


def utcnow() -> datetime:
    return datetime.now(UTC)


def json_text(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))
