import json

import pytest
from pydantic import ValidationError

from app.plan import SemanticPlan, parse_plan


def valid_plan_dict():
    return {
        "schema_version": "1",
        "scope": {"environment_key": "env123", "feature_name": "hillstrom_arm"},
        "operators": ["clean_exposures", "cohort_aggregate"],
        "variations": ["mens"],
        "metric": {"event": "visit", "aggregation": "rate"},
        "covariates": [],
        "filters": [],
    }


def test_valid_plan_parses():
    plan = SemanticPlan.model_validate(valid_plan_dict())
    assert plan.metric.event == "visit"
    assert [operator.value for operator in plan.operators] == ["clean_exposures", "cohort_aggregate"]


def test_unknown_top_level_field_is_rejected():
    raw = valid_plan_dict() | {"unexpected": "drop me"}
    with pytest.raises(ValidationError):
        SemanticPlan.model_validate(raw)


def test_unknown_nested_field_is_rejected():
    raw = valid_plan_dict()
    raw["metric"] = {"event": "visit", "aggregation": "rate", "unexpected": True}
    with pytest.raises(ValidationError):
        SemanticPlan.model_validate(raw)


def test_out_of_enum_aggregation_is_rejected():
    raw = valid_plan_dict()
    raw["metric"] = {"event": "visit", "aggregation": "median"}
    with pytest.raises(ValidationError):
        SemanticPlan.model_validate(raw)


def test_missing_metric_is_rejected():
    raw = valid_plan_dict()
    del raw["metric"]
    with pytest.raises(ValidationError):
        SemanticPlan.model_validate(raw)


def test_parse_plan_strips_fenced_json():
    raw = "```json\n" + json.dumps(valid_plan_dict()) + "\n```"
    assert parse_plan(raw).metric.aggregation.value == "rate"
