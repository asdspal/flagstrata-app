import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.emit import compile_plan, emit_cuped_adjust
from app.executor import fetch_readonly
from app.plan import SemanticPlan
from tests.integration.fixture_helpers import exposure, insert_event_rows, outcome


def plan(environment_key="env123"):
    return SemanticPlan.model_validate(
        {
            "schema_version": "1",
            "scope": {"environment_key": environment_key, "feature_name": "hillstrom_arm"},
            "operators": [
                "clean_exposures",
                "anchor_pre_treatment_traits",
                "cuped_adjust",
                "cohort_aggregate",
            ],
            "variations": ["mens"],
            "metric": {"event": "spend", "aggregation": "mean"},
            "covariates": ["history"],
            "filters": [],
        }
    )


def test_cuped_fragment_computes_theta_and_adjusted_outcome():
    sql, params = emit_cuped_adjust(plan())
    assert "COVAR_SAMP(metric_rows.raw_outcome, metric_rows.covariate) OVER ()" in sql
    assert "VAR_SAMP(metric_rows.covariate) OVER ()" in sql
    assert "adjusted_outcome" in sql
    assert params == [True]


def test_compile_requires_covariate_for_cuped():
    raw = plan().model_dump(mode="json")
    raw["covariates"] = []
    invalid = SemanticPlan.model_validate(raw)
    with pytest.raises(ValueError, match="covariate"):
        compile_plan(invalid)


@pytest.mark.asyncio
async def test_cuped_variance_reduction_on_correlated_fixture():
    env = "m2cuped" + uuid.uuid4().hex[:8]
    base = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=2)
    rows = []
    for index in range(10):
        identifier = f"cuped-{index}"
        rows.append(exposure(env, identifier, "mens", base, traits='{"history": ' + str(index) + "}"))
        rows.append(outcome(env, identifier, "spend", base + timedelta(minutes=5), value=str(index * 2 + (0.2 if index % 2 else 0.0))))
    await insert_event_rows(rows)

    sql, params = compile_plan(plan(env))
    rows = await fetch_readonly(sql, params)
    row = next(item for item in rows if item["variation"] == "mens")
    reduction = float(row["variance_reduction"])
    assert 0.0 < reduction < 1.0
    assert reduction > 0.9
    assert abs(float(row["value"]) - 9.1) < 0.0001
