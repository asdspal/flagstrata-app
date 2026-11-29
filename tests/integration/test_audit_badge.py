import uuid

import httpx
import pytest

from app.audit import build_audit
from app.config import get_settings
from app.main import app
from app.plan import SemanticPlan
from app.state import state_fetchrow


def sample_plan():
    return SemanticPlan.model_validate(
        {
            "schema_version": "1",
            "scope": {"environment_key": "env123", "feature_name": "hillstrom_arm"},
            "operators": ["clean_exposures", "cohort_aggregate"],
            "variations": ["mens"],
            "metric": {"event": "visit", "aggregation": "rate"},
            "covariates": [],
            "filters": [],
        }
    )


def test_build_audit_names_operators_in_plan_order_and_stable_hash():
    plan = sample_plan()
    first = build_audit(plan, "SELECT 1", [], "2026-01-01T00:00:00+00:00", "test-model")
    second = build_audit(plan, "SELECT 1", [], "2026-01-01T00:00:00+00:00", "test-model")
    assert first["operators_applied"] == ["clean_exposures", "cohort_aggregate"]
    assert first["covariate"] is None
    assert first["plan_sha256"] == second["plan_sha256"]
    assert len(first["plan_sha256"]) == 64
    assert first["data_as_of"] == "2026-01-01T00:00:00+00:00"
    assert first["model_id"] == "test-model"
    assert first["dialect"] == "postgresql"


@pytest.mark.asyncio
async def test_accepted_turn_persists_matching_compiled_query_and_refusal_does_not():
    settings = get_settings()
    identity = "audit-" + uuid.uuid4().hex[:10]
    payload = {
        "environment_key": settings.flagsmith_hillstrom_env_key,
        "feature_name": settings.hillstrom_flag_name,
        "question": "What was the visit rate in the mens arm?",
        "identity_key": identity,
    }
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        accepted = await client.post("/ask", json=payload)
        assert accepted.status_code == 200, accepted.text
        body = accepted.json()
        audit = body["audit"]
        assert audit["operators_applied"] == ["clean_exposures", "cohort_aggregate"]
        assert audit["plan_sha256"]
        assert audit["data_as_of"]
        assert audit["model_id"]
        assert audit["dialect"] == "postgresql"

        row = await state_fetchrow(
            """
            SELECT cq.sql_sha256, cq.emitter_version
            FROM compiled_query cq
            JOIN semantic_plan sp ON sp.id = cq.plan_id
            JOIN cohort_question q ON q.id = sp.question_id
            WHERE q.session_identity = $1
            ORDER BY cq.id DESC LIMIT 1
            """,
            (identity,),
        )
        assert row is not None
        assert row["sql_sha256"]
        assert row["emitter_version"]

        refused_identity = "audit-ref-" + uuid.uuid4().hex[:8]
        payload["identity_key"] = refused_identity
        payload["question"] = "What was the purchase rate among visitors in the mens arm?"
        refused = await client.post("/ask", json=payload)
        assert refused.status_code == 409, refused.text
        row = await state_fetchrow(
            """
            SELECT sp.validator_verdict, COUNT(cq.id) AS compiled_rows
            FROM semantic_plan sp
            JOIN cohort_question q ON q.id = sp.question_id
            LEFT JOIN compiled_query cq ON cq.plan_id = sp.id
            WHERE q.session_identity = $1
            GROUP BY sp.validator_verdict
            """,
            (refused_identity,),
        )
        assert row is not None
        assert row["validator_verdict"] == "refused"
        assert int(row["compiled_rows"]) == 0
