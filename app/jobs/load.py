"""Load the deterministic Hillstrom sample as Flagsmith events."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
from datetime import datetime, timedelta, tzinfo
from unittest import mock

import asyncpg
import flagsmith.analytics
from flagsmith import EventProcessorConfig, Flagsmith

from app.config import Settings, get_settings
from app.state import state_dsn
from data.dataset import FULL_COHORT_SIZE, DatasetRow, EventSpec, load_sample, redate_events

logger = logging.getLogger(__name__)

BATCH_SIZE = 200


class _Clock:
    current: datetime


def _controlled_datetime(clock: _Clock) -> type:
    """A duck-typed replacement for the datetime class the SDK stamps events with."""

    class ControlledDatetime:
        @classmethod
        def now(cls, tz: tzinfo | None = None) -> datetime:
            if tz is not None:
                return clock.current.astimezone(tz)
            return clock.current

    return ControlledDatetime


def make_events_client(settings: Settings, environment_key: str) -> Flagsmith:
    return Flagsmith(
        environment_key=environment_key,
        enable_events=True,
        api_url=f"{settings.flagsmith_api_url}/api/v1/",
        event_processor_config=EventProcessorConfig(
            events_api_url=f"{settings.flagsmith_api_url}/api/",
            max_buffer_items=BATCH_SIZE,
            flush_interval_seconds=3600.0,
        ),
    )


def _numeric_value(event: EventSpec) -> float | int | str | None:
    if event.value is None:
        return None
    try:
        return float(event.value)
    except ValueError:
        return event.value


def event_digest(rows: list[DatasetRow], events: list[EventSpec]) -> str:
    """Time-invariant digest: identities plus each event's offset from its exposure."""
    exposure_by_identity = {
        event.identifier: event.timestamp for event in events if event.event == "$flag_exposure"
    }
    lines = []
    for event in sorted(events, key=lambda e: (e.identifier, e.timestamp, e.event)):
        offset = (event.timestamp - exposure_by_identity[event.identifier]).total_seconds()
        lines.append(f"{event.identifier}|{event.event}|{event.feature_name or ''}|{event.value or ''}|{offset:.0f}")
    lines.append("identities:" + ",".join(sorted(row.identity for row in rows)))
    return hashlib.sha256("\n".join(lines).encode()).hexdigest()


async def align_experiment_window(settings: Settings, earliest: datetime) -> None:
    """The platform rolls up exposures inside [experiment.started_at, refresh time).

    The cohort is re-dated into the days before the load, so the local demo
    experiment's start must precede the window; the field is read-only in the
    API, so the loader sets it directly in the local stack's database.
    """
    conn = await asyncpg.connect(state_dsn(settings))
    try:
        await conn.execute(
            "UPDATE experimentation_experiment SET started_at = $1 WHERE name = 'hillstrom_arm_test'",
            earliest - timedelta(hours=1),
        )
    finally:
        await conn.close()


async def count_events(settings: Settings, environment_key: str, event: str) -> int:
    conn = await asyncpg.connect(state_dsn(settings))
    try:
        value = await conn.fetchval(
            "SELECT COUNT(*) FROM public.experimentation_sdkexperimentationevent WHERE environment_key = $1 AND event = $2",
            environment_key,
            event,
        )
        return int(value or 0)
    finally:
        await conn.close()


async def ingest_cohort(
    rows: list[DatasetRow],
    settings: Settings | None = None,
    environment_key: str | None = None,
) -> dict[str, object]:
    """Two-phase ingest: exposures flush before outcomes are sent (R-025, D-010)."""
    settings = settings or get_settings()
    env_key = environment_key or settings.flagsmith_hillstrom_env_key
    events = redate_events(rows, settings.event_window_days, environment_key=env_key)
    exposures = [event for event in events if event.event == "$flag_exposure"]
    outcomes = [event for event in events if event.event != "$flag_exposure"]
    if env_key == settings.flagsmith_hillstrom_env_key:
        await align_experiment_window(settings, min(event.timestamp for event in events))

    # The events API writes synchronously and can exceed the SDK's 3s default on
    # large batches; a timed-out batch was already written, so the retry double-writes.
    flagsmith.analytics.EVENTS_REQUEST_TIMEOUT_SECONDS = 30.0  # type: ignore[misc]
    client = make_events_client(settings, env_key)
    clock = _Clock()
    try:
        with mock.patch.object(flagsmith.analytics, "datetime", _controlled_datetime(clock)):
            for index, event in enumerate(exposures):
                clock.current = event.timestamp
                client.track_exposure_event(
                    event.feature_name or settings.hillstrom_flag_name,
                    identifier=event.identifier,
                    value=event.value,
                    traits=dict(event.traits) if event.traits else None,
                )
                if (index + 1) % BATCH_SIZE == 0:
                    client.flush_events()
            client.flush_events()
            confirmed = await count_events(settings, env_key, "$flag_exposure")
            if confirmed < len(exposures):
                raise RuntimeError(f"exposure confirmation read found {confirmed} of {len(exposures)} rows")
            for index, event in enumerate(outcomes):
                clock.current = event.timestamp
                client.track_event(event.event, identifier=event.identifier, value=_numeric_value(event))
                if (index + 1) % BATCH_SIZE == 0:
                    client.flush_events()
            client.flush_events()
    finally:
        client.close(timeout_seconds=30)

    return {
        "environment_key": env_key,
        "exposures": len(exposures),
        "outcomes": len(outcomes),
        "rejected": 0,
        "digest": event_digest(rows, events),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sample-size", type=int, default=None)
    parser.add_argument("--seed", type=int, default=None)
    parser.add_argument("--environment-key", type=str, default=None)
    parser.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = get_settings()
    sample_size = args.sample_size or settings.sample_size
    rows = load_sample(settings, sample_size=sample_size, seed=args.seed)
    payload: dict[str, object]
    if args.dry_run:
        outcome_count = sum(1 for row in rows if row.visit) + sum(1 for row in rows if row.conversion)
        payload = {
            "dry_run": True,
            "sample_size": len(rows),
            "full_cohort_available": len(rows) == FULL_COHORT_SIZE,
            "exposures": len(rows),
            "outcomes": outcome_count,
            "rejected": 0,
        }
    else:
        summary = asyncio.run(ingest_cohort(rows, settings, environment_key=args.environment_key))
        payload = {
            "dry_run": False,
            "sample_size": len(rows),
            "full_cohort_available": len(rows) == FULL_COHORT_SIZE,
        }
        payload.update(summary)
    print(json.dumps(payload, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
