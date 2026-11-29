"""Spike S8 regression: outcomes at the exposure timestamp count; earlier outcomes do not."""

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.emit import compile_plan
from app.executor import fetch_readonly
from app.plan import SemanticPlan
from tests.integration.fixture_helpers import exposure, insert_event_rows, outcome


@pytest.mark.asyncio
async def test_before_exposure_excluded_and_same_timestamp_included():
    env = "m2attr" + uuid.uuid4().hex[:10]
    base = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=2)
    await insert_event_rows(
        [
            exposure(env, "id-0", "mens", base),
            outcome(env, "id-0", "visit", base - timedelta(minutes=1)),
            outcome(env, "id-0", "visit", base),
        ]
    )
    plan = SemanticPlan.model_validate(
        {
            "schema_version": "1",
            "scope": {"environment_key": env, "feature_name": "hillstrom_arm"},
            "operators": ["clean_exposures", "anchor_pre_treatment_traits", "cohort_aggregate"],
            "variations": ["mens"],
            "metric": {"event": "visit", "aggregation": "count"},
            "covariates": [],
            "filters": [],
        }
    )
    sql, params = compile_plan(plan)
    rows = await fetch_readonly(sql, params)
    row = next(item for item in rows if item["variation"] == "mens")
    assert float(row["value"]) == 1.0
