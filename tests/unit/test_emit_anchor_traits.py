from app.emit import compile_plan, emit_anchor_pre_treatment_traits
from app.plan import SemanticPlan


def plan():
    return SemanticPlan.model_validate(
        {
            "schema_version": "1",
            "scope": {"environment_key": "env123", "feature_name": "hillstrom_arm"},
            "operators": ["clean_exposures", "anchor_pre_treatment_traits", "cohort_aggregate"],
            "variations": ["mens"],
            "metric": {"event": "visit", "aggregation": "rate"},
            "covariates": ["history"],
            "filters": [],
        }
    )


def test_covariate_projection_comes_from_exposure_traits_json():
    sql, params = emit_anchor_pre_treatment_traits(plan())
    assert "c.traits::jsonb ->> $4::text" in sql
    assert "COALESCE" in sql
    assert params[1] == "history"


def test_outcome_join_is_inclusive_at_first_exposure():
    sql, _params = compile_plan(plan())
    assert "o.timestamp >= c.first_exposure_at" in sql
    assert "o.timestamp > c.first_exposure_at" not in sql
