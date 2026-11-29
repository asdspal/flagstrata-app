from app.plan import SemanticPlan
from app.validate import RequestScope, ValidationContext, validate

CONTEXT = ValidationContext(
    post_exposure_events=frozenset({"visit", "purchase", "spend"}),
    pre_exposure_traits=frozenset({"segment", "channel", "history_segment"}),
)


def plan(filters=None, covariates=None, group_by=None):
    return SemanticPlan.model_validate(
        {
            "schema_version": "1",
            "scope": {"environment_key": "env123", "feature_name": "hillstrom_arm"},
            "operators": ["clean_exposures", "cohort_aggregate"],
            "variations": ["mens"],
            "metric": {"event": "purchase", "aggregation": "rate"},
            "covariates": covariates or [],
            "filters": filters or [],
            "group_by": group_by or [],
        }
    )


def test_post_exposure_filter_is_refused_by_name():
    verdict = validate(
        plan(filters=[{"variable": "visit", "op": "eq", "value": 1}]),
        RequestScope("env123", "hillstrom_arm"),
        CONTEXT,
    )
    assert verdict.status == "refused"
    assert verdict.reason_code == "POST_EXPOSURE_COVARIATE"
    assert verdict.named_variable == "visit"


def test_post_exposure_covariate_is_refused_by_name():
    verdict = validate(plan(covariates=["spend"]), RequestScope("env123", "hillstrom_arm"), CONTEXT)
    assert verdict.status == "refused"
    assert verdict.reason_code == "POST_EXPOSURE_COVARIATE"
    assert verdict.named_variable == "spend"


def test_post_exposure_grouping_is_refused_by_name():
    verdict = validate(plan(group_by=["visit"]), RequestScope("env123", "hillstrom_arm"), CONTEXT)
    assert verdict.status == "refused"
    assert verdict.reason_code == "POST_EXPOSURE_COVARIATE"
    assert verdict.named_variable == "visit"


def test_pre_exposure_trait_passes():
    verdict = validate(
        plan(filters=[{"variable": "segment", "op": "eq", "value": "mens"}]),
        RequestScope("env123", "hillstrom_arm"),
        CONTEXT,
    )
    assert verdict.status == "accepted"


def test_metric_event_itself_does_not_trigger_refusal():
    verdict = validate(plan(), RequestScope("env123", "hillstrom_arm"), CONTEXT)
    assert verdict.status == "accepted"
