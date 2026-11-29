"""Every outcome timestamp must strictly follow its identity's exposure (R-025)."""

import uuid

import asyncpg
import pytest

from app.config import get_settings
from app.jobs.load import ingest_cohort
from app.state import state_dsn
from data.dataset import load_sample
from tests.integration.fixture_helpers import create_events_environment


def fresh_environment_key() -> str:
    return create_events_environment(f"ordering-{uuid.uuid4().hex[:10]}")


async def ordering_violations(environment_key: str) -> int:
    settings = get_settings()
    conn = await asyncpg.connect(state_dsn(settings))
    try:
        return await conn.fetchval(
            """
            WITH exposures AS (
                SELECT identifier, MIN(timestamp) AS exposure_at
                FROM public.experimentation_sdkexperimentationevent
                WHERE environment_key = $1 AND event = '$flag_exposure'
                GROUP BY identifier
            )
            SELECT COUNT(*)
            FROM public.experimentation_sdkexperimentationevent e
            JOIN exposures x ON x.identifier = e.identifier
            WHERE e.environment_key = $1
              AND e.event <> '$flag_exposure'
              AND e.timestamp <= x.exposure_at
            """,
            environment_key,
        )
    finally:
        await conn.close()


async def event_counts(environment_key: str) -> dict[str, int]:
    settings = get_settings()
    conn = await asyncpg.connect(state_dsn(settings))
    try:
        rows = await conn.fetch(
            """
            SELECT event, COUNT(*) AS n
            FROM public.experimentation_sdkexperimentationevent
            WHERE environment_key = $1
            GROUP BY event
            """,
            environment_key,
        )
        return {row["event"]: row["n"] for row in rows}
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_ordering_at_spike_scale():
    settings = get_settings()
    env_key = fresh_environment_key()
    rows = load_sample(settings, sample_size=500)
    summary = await ingest_cohort(rows, settings, environment_key=env_key)
    assert summary["exposures"] == 500
    counts = await event_counts(env_key)
    assert counts.get("$flag_exposure", 0) == 500
    assert await ordering_violations(env_key) == 0


@pytest.mark.asyncio
async def test_ordering_at_default_scale():
    settings = get_settings()
    env_key = fresh_environment_key()
    rows = load_sample(settings, sample_size=settings.sample_size)
    summary = await ingest_cohort(rows, settings, environment_key=env_key)
    assert summary["exposures"] == settings.sample_size
    assert summary["rejected"] == 0
    assert await ordering_violations(env_key) == 0
