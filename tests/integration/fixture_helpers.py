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


def create_events_environment(name: str) -> str:
    """Create a fresh environment with the warehouse connection event storage requires."""
    import httpx

    settings = get_settings()
    client = httpx.Client(
        base_url=settings.flagsmith_api_url,
        headers={"Authorization": f"Token {settings.flagsmith_admin_token}"},
        timeout=20.0,
    )
    projects = client.get("/api/v1/projects/").json()
    items = projects if isinstance(projects, list) else projects.get("results", [])
    project = next(item for item in items if item["name"] == settings.flagsmith_project_name)
    response = client.post("/api/v1/environments/", json={"name": name, "project": project["id"]})
    response.raise_for_status()
    api_key = response.json()["api_key"]
    connection = client.post(
        f"/api/v1/environments/{api_key}/warehouse-connections/",
        json={"warehouse_type": "postgres", "config": {"source": "flagsmith_database"}},
    )
    connection.raise_for_status()
    return api_key
