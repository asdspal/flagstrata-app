import os
import statistics
import time
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import asyncpg
import pytest

from app.config import get_settings
from app.emit import compile_plan
from app.executor import fetch_readonly
from app.plan import SemanticPlan
from app.state import state_dsn

EVIDENCE_DIR = Path(__file__).resolve().parents[3] / "workspace" / "flagstrata" / "3_implementation" / "plan" / "evidence"
ENVIRONMENT_KEY = "m2latency0000"
THRESHOLD_MS = 1500.0


def latency_plan(environment_key: str, variations: list[str]) -> SemanticPlan:
    return SemanticPlan.model_validate(
        {
            "schema_version": "1",
            "scope": {"environment_key": environment_key, "feature_name": "hillstrom_arm"},
            "operators": ["clean_exposures", "cohort_aggregate"],
            "variations": variations,
            "metric": {"event": "visit", "aggregation": "rate"},
            "covariates": [],
            "filters": [],
        }
    )


async def seed_latency_cohort(identity_count: int) -> None:
    settings = get_settings()
    conn = await asyncpg.connect(state_dsn(settings))
    try:
        await conn.execute(
            "DELETE FROM public.experimentation_sdkexperimentationevent WHERE environment_key = $1",
            ENVIRONMENT_KEY,
        )
        base = datetime.now(UTC).replace(microsecond=0) - timedelta(days=1)
        rows = []
        for index in range(identity_count):
            identifier = f"lat-{index:05d}"
            variation = f"var{index % 20:02d}"
            exposure_at = base + timedelta(seconds=index % 300)
            rows.append(
                (
                    ENVIRONMENT_KEY,
                    "$flag_exposure",
                    "hillstrom_arm",
                    exposure_at,
                    exposure_at,
                    identifier,
                    variation,
                    "{}",
                    "{}",
                    "python",
                    "m2-latency",
                )
            )
            if index % 2 == 0:
                outcome_at = exposure_at + timedelta(minutes=10)
                rows.append(
                    (
                        ENVIRONMENT_KEY,
                        "visit",
                        None,
                        outcome_at,
                        outcome_at,
                        identifier,
                        "1",
                        None,
                        "{}",
                        "python",
                        "m2-latency",
                    )
                )
        await conn.executemany(
            """
            INSERT INTO public.experimentation_sdkexperimentationevent
                (environment_key, event, feature_name, timestamp, collected_at, identifier,
                 value, traits, metadata, sdk_language, sdk_version)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
            """,
            rows,
        )
    finally:
        await conn.close()


@pytest.mark.asyncio
async def test_compiler_turn_p95_excluding_model():
    settings = get_settings()
    real_env = os.environ.get("LATENCY_ENVIRONMENT_KEY", "")
    if real_env:
        variations = ["control", "mens", "womens"]
        environment_key = real_env
    else:
        variations = [f"var{index:02d}" for index in range(20)]
        environment_key = ENVIRONMENT_KEY
        await seed_latency_cohort(settings.sample_size)
    sql, params = compile_plan(latency_plan(environment_key, variations))
    warmup = await fetch_readonly(sql, params)
    assert len(warmup) == len(variations)

    timings_ms = []
    for _ in range(20):
        started = time.perf_counter()
        rows = await fetch_readonly(sql, params)
        elapsed = (time.perf_counter() - started) * 1000
        assert len(rows) == len(variations)
        timings_ms.append(elapsed)

    ordered = sorted(timings_ms)
    p95 = ordered[18]
    mean = statistics.fmean(timings_ms)
    lines = [
        "M2.6 compiler latency, model call stubbed/excluded",
        "cohort: synthetic, seeded in this test; M3.5 re-runs against the real cohort",
        f"sample_size_identities={settings.sample_size}",
        f"result_rows={len(variations)}",
        f"environment_key={environment_key}",
        f"cohort={'real' if real_env else 'synthetic'}",
        "samples=20",
        "warmup=1 un-timed execution",
        f"mean_ms={mean:.2f}",
        f"p95_ms={p95:.2f}",
        f"threshold_ms={THRESHOLD_MS:.2f}",
        f"verdict={'pass' if p95 < THRESHOLD_MS else 'fail'}",
        "timings_ms=" + ",".join(f"{value:.2f}" for value in timings_ms),
        f"run_token={uuid.uuid4().hex[:8]}",
    ]
    evidence = EVIDENCE_DIR / ("M3.5-latency.txt" if real_env else "M2.6.txt")
    evidence.write_text("\n".join(lines) + "\n", encoding="utf-8")
    assert p95 < THRESHOLD_MS
