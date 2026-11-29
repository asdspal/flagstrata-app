import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app.emit import compile_plan
from app.executor import fetch_readonly
from app.plan import SemanticPlan
from tests.integration.fixture_helpers import exposure, insert_event_rows


def plan_for(environment_key):
    return SemanticPlan.model_validate(
        {
            "schema_version": "1",
            "scope": {"environment_key": environment_key, "feature_name": "hillstrom_arm"},
            "operators": ["clean_exposures", "cohort_aggregate"],
            "variations": ["mens"],
            "metric": {"event": "visit", "aggregation": "rate"},
            "covariates": [],
            "filters": [],
        }
    )


@pytest.mark.asyncio
async def test_duplicate_exposures_do_not_change_answer_and_quarantine_applies():
    env = "m2dedup" + uuid.uuid4().hex[:10]
    base = datetime.now(UTC).replace(microsecond=0) - timedelta(hours=3)
    rows = []
    for index in range(3):
        rows.append(exposure(env, f"id-{index}", "mens", base + timedelta(minutes=index)))
        rows.append(
            {
                "environment_key": env,
                "event": "visit",
                "identifier": f"id-{index}",
                "timestamp": base + timedelta(hours=1, minutes=index),
                "value": "1",
            }
        )
    rows.append(exposure(env, "id-0", "mens", base + timedelta(minutes=30)))
    rows.append(exposure(env, "multi", "mens", base))
    rows.append(exposure(env, "multi", "womens", base + timedelta(minutes=1)))
    rows.append(exposure(env, "empty", "", base))
    await insert_event_rows(rows)

    sql, params = compile_plan(plan_for(env))
    result = await fetch_readonly(sql, params)
    row = next(item for item in result if item["variation"] == "mens")
    assert int(row["n_identities"]) == 3
    assert float(row["value"]) == 1.0

    reference = await fetch_readonly(
        """
        WITH counts AS (
            SELECT identifier, COUNT(DISTINCT value) AS variation_count
            FROM flagsmith_events
            WHERE environment_key = $1 AND event = '$flag_exposure' AND feature_name = 'hillstrom_arm'
            GROUP BY identifier
        )
        SELECT COUNT(DISTINCT e.identifier) AS n
        FROM flagsmith_events e
        JOIN counts ON counts.identifier = e.identifier AND counts.variation_count = 1
        WHERE e.environment_key = $1 AND e.event = '$flag_exposure' AND e.feature_name = 'hillstrom_arm'
          AND e.value = 'mens'
        """,
        (env,),
    )
    assert int(reference[0]["n"]) == 3
