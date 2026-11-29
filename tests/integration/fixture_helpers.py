"""Small direct-database fixture helpers for compiler integration tests."""

from __future__ import annotations

from datetime import datetime
from typing import Any

import asyncpg

from app.config import get_settings
from app.state import state_dsn


async def insert_event_rows(rows: list[dict[str, Any]]) -> None:
    settings = get_settings()
    conn = await asyncpg.connect(state_dsn(settings))
    try:
        await conn.executemany(
            """
            INSERT INTO public.experimentation_sdkexperimentationevent
                (environment_key, event, feature_name, timestamp, collected_at, identifier,
                 value, traits, metadata, sdk_language, sdk_version)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
            """,
            [
                (
                    row["environment_key"],
                    row["event"],
                    row.get("feature_name"),
                    row["timestamp"],
                    row.get("collected_at", row["timestamp"]),
                    row["identifier"],
                    row.get("value"),
                    row.get("traits"),
                    row.get("metadata", "{}"),
                    "python",
                    "m2-test",
                )
                for row in rows
            ],
        )
    finally:
        await conn.close()


def exposure(environment_key: str, identifier: str, variation: str | None, timestamp: datetime, traits: str = "{}") -> dict[str, Any]:
    return {
        "environment_key": environment_key,
        "event": "$flag_exposure",
        "feature_name": "hillstrom_arm",
        "identifier": identifier,
        "variation": variation,
        "value": variation,
        "timestamp": timestamp,
        "traits": traits,
    }


def outcome(
    environment_key: str,
    identifier: str,
    event: str,
    timestamp: datetime,
    value: str = "1",
) -> dict[str, Any]:
    return {
        "environment_key": environment_key,
        "event": event,
        "identifier": identifier,
        "timestamp": timestamp,
        "value": value,
    }
