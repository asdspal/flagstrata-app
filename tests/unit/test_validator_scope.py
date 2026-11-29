from app.plan import SemanticPlan
from app.validate import RequestScope, validate


def plan(environment_key="env123", feature_name="hillstrom_arm"):
    return SemanticPlan.model_validate(
        {
            "schema_version": "1",
            "scope": {"environment_key": environment_key, "feature_name": feature_name},
            "operators": ["clean_exposures", "cohort_aggregate"],
            "variations": ["mens"],
            "metric": {"event": "visit", "aggregation": "rate"},
            "covariates": [],
            "filters": [],
        }
    )


def test_matching_scope_is_accepted():
    verdict = validate(plan(), RequestScope("env123", "hillstrom_arm"))
    assert verdict.status == "accepted"
    assert verdict.reason_code is None


def test_environment_mismatch_is_refused():
    verdict = validate(plan(environment_key="otherenv"), RequestScope("env123", "hillstrom_arm"))
    assert verdict.status == "refused"
    assert verdict.reason_code == "SCOPE_MISMATCH"
    assert verdict.named_variable == "environment_key"


def test_feature_mismatch_is_refused():
    verdict = validate(plan(feature_name="other_flag"), RequestScope("env123", "hillstrom_arm"))
    assert verdict.status == "refused"
    assert verdict.reason_code == "SCOPE_MISMATCH"
    assert verdict.named_variable == "feature_name"
