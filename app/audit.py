"""Audit-badge construction."""

from __future__ import annotations

import hashlib
from typing import Any

from app.plan import SemanticPlan
from app.state import json_text


def canonical_plan_hash(plan: SemanticPlan) -> str:
    return hashlib.sha256(json_text(plan.model_dump(mode="json")).encode()).hexdigest()


def build_audit(
    plan: SemanticPlan,
    sql: str,
    params: list[Any],
    data_as_of: str,
    model_id: str,
) -> dict[str, Any]:
    _ = (sql, params)
    return {
        "operators_applied": [str(operator) for operator in plan.operators],
        "covariate": plan.covariates[0] if plan.covariates else None,
        "plan_sha256": canonical_plan_hash(plan),
        "data_as_of": data_as_of,
        "model_id": model_id,
        "dialect": "postgresql",
    }
