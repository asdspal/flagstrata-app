from app.emit import compile_plan, emit_clean_exposures
from app.plan import SemanticPlan


def plan(operators=None):
    return SemanticPlan.model_validate(
        {
            "schema_version": "1",
            "scope": {"environment_key": "env123", "feature_name": "hillstrom_arm"},
            "operators": operators or ["clean_exposures", "cohort_aggregate"],
            "variations": ["mens"],
            "metric": {"event": "visit", "aggregation": "rate"},
            "covariates": [],
            "filters": [],
        }
    )


def test_clean_exposures_deduplicates_to_min_timestamp():
    sql, params = emit_clean_exposures(plan())
    assert "MIN(" not in sql or "ROW_NUMBER()" in sql
    assert "ROW_NUMBER() OVER" in sql
    assert "ORDER BY timestamp, collected_at" in sql
    assert "value IS NOT NULL" in sql
    assert "value <> ''" in sql
    assert "COUNT(DISTINCT variation)" in sql
    assert "variation_count = 1" in sql
    assert params[:3] == ["env123", "hillstrom_arm", ["mens"]]


def test_compile_has_no_interpolated_plan_values():
    sql, _params = compile_plan(plan())
    assert "env123" not in sql
    assert "hillstrom_arm" not in sql
    assert "mens" not in sql
    assert "visit" not in sql


def test_compile_requires_clean_exposures():
    try:
        compile_plan(plan(operators=["cohort_aggregate"]))
    except ValueError as exc:
        assert "clean_exposures" in str(exc)
    else:
        raise AssertionError("compile accepted a plan without clean_exposures")
