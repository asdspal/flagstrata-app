"""Temporary deterministic question-to-plan adapter used until the model client lands in M4."""

from __future__ import annotations

import json
import re
from typing import Any

from app.validate import RequestScope

_ARMS = ("mens", "womens", "control", "variant")


def compile_question_stub(question: str, scope: RequestScope) -> str:
    lowered = question.lower()
    environment_key = "meta" if "meta environment" in lowered else scope.environment_key
    variation = next((arm for arm in _ARMS if re.search(rf"\b{re.escape(arm)}\b", lowered)), "mens")

    if "frobnicate" in lowered:
        metric_event = "frobnicate"
    elif "purchase" in lowered:
        metric_event = "purchase"
    elif "spend" in lowered:
        metric_event = "spend"
    else:
        metric_event = "visit"
    aggregation = "mean" if metric_event == "spend" else "rate"

    operators = ["clean_exposures", "cohort_aggregate"]
    if "cuped" in lowered:
        operators.insert(1, "cuped_adjust")

    filters: list[dict[str, Any]] = []
    if "among visitors" in lowered or "conditioning on visit" in lowered:
        filters.append({"variable": "visit", "op": "eq", "value": 1})

    plan = {
        "schema_version": "1",
        "scope": {"environment_key": environment_key, "feature_name": scope.feature_name},
        "operators": operators,
        "variations": [variation],
        "metric": {"event": metric_event, "aggregation": aggregation},
        "covariates": [],
        "filters": filters,
        "group_by": [],
    }
    return json.dumps(plan, sort_keys=True, separators=(",", ":"))
