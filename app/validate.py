"""Pure semantic-plan validation and typed refusals."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from app.plan import Operator, SemanticPlan

RefusalReason = Literal[
    "POST_EXPOSURE_COVARIATE",
    "SCOPE_MISMATCH",
    "UNSUPPORTED_OPERATOR",
    "UNKNOWN_METRIC",
]


@dataclass(frozen=True)
class RequestScope:
    environment_key: str
    feature_name: str


@dataclass(frozen=True)
class ValidationContext:
    post_exposure_events: frozenset[str] = frozenset()
    pre_exposure_traits: frozenset[str] = frozenset()
    known_metric_events: frozenset[str] | None = None
    enabled_operators: frozenset[str] | None = None


@dataclass(frozen=True)
class Verdict:
    status: Literal["accepted", "refused"]
    reason_code: RefusalReason | None = None
    reason: str | None = None
    named_variable: str | None = None


def accepted() -> Verdict:
    return Verdict(status="accepted")


def refused(reason_code: RefusalReason, reason: str, named_variable: str | None = None) -> Verdict:
    return Verdict(status="refused", reason_code=reason_code, reason=reason, named_variable=named_variable)


def validate(
    plan: SemanticPlan,
    request_scope: RequestScope,
    context: ValidationContext | None = None,
) -> Verdict:
    context = context or ValidationContext()
    plan_environment = plan.scope.environment_key.strip()
    plan_feature = plan.scope.feature_name.strip()
    request_environment = request_scope.environment_key.strip()
    request_feature = request_scope.feature_name.strip()

    if plan_environment != request_environment:
        return refused(
            "SCOPE_MISMATCH",
            "the plan names a different environment from the request scope",
            "environment_key",
        )
    if plan_feature != request_feature:
        return refused(
            "SCOPE_MISMATCH",
            "the plan names a different feature from the request scope",
            "feature_name",
        )

    supported = {operator.value for operator in Operator}
    for operator in plan.operators:
        if str(operator) not in supported:
            return refused(
                "UNSUPPORTED_OPERATOR",
                "the plan names an operator outside the closed compiler vocabulary",
                str(operator),
            )

    if context.enabled_operators is not None:
        for operator in plan.operators:
            if str(operator) not in context.enabled_operators:
                return refused(
                    "UNSUPPORTED_OPERATOR",
                    "the operator is in the schema but is not enabled in this compiler build",
                    str(operator),
                )

    if Operator.CUPED_ADJUST in plan.operators and (
        Operator.ANCHOR_PRE_TREATMENT_TRAITS not in plan.operators or not plan.covariates
    ):
        return refused(
            "UNSUPPORTED_OPERATOR",
            "cuped_adjust is unsupported without the pre-treatment trait anchor and a covariate",
            Operator.CUPED_ADJUST.value,
        )

    if context.known_metric_events is not None and plan.metric.event not in context.known_metric_events:
        return refused(
            "UNKNOWN_METRIC",
            "the metric event is not defined for this environment",
            plan.metric.event,
        )

    conditioned_names = [item.variable for item in plan.filters]
    conditioned_names.extend(plan.covariates)
    conditioned_names.extend(plan.group_by)
    for name in conditioned_names:
        if name in context.post_exposure_events and name not in context.pre_exposure_traits:
            return refused(
                "POST_EXPOSURE_COVARIATE",
                "conditioning on a post-exposure outcome would bias the cohort estimate",
                name,
            )

    return accepted()
