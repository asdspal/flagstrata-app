"""Deterministic semantic-plan to PostgreSQL emitter."""

from __future__ import annotations

from typing import Any

from app.plan import Operator, SemanticPlan

EMITTER_VERSION = "m2-fixed-v1"

CLEAN_EXPOSURES_SQL = """
exposure_rows AS (
    SELECT identifier, value AS variation, timestamp, collected_at, traits
    FROM flagsmith_events
    WHERE environment_key = $1
      AND event = '$flag_exposure'
      AND feature_name = $2
      AND value IS NOT NULL
      AND value <> ''
),
variation_counts AS (
    SELECT identifier, COUNT(DISTINCT variation) AS variation_count
    FROM exposure_rows
    GROUP BY identifier
),
ranked_exposures AS (
    SELECT exposure_rows.*,
           variation_counts.variation_count,
           ROW_NUMBER() OVER (PARTITION BY exposure_rows.identifier ORDER BY timestamp, collected_at) AS exposure_rank
    FROM exposure_rows
    JOIN variation_counts ON variation_counts.identifier = exposure_rows.identifier
),
clean_exposures AS (
    SELECT identifier, variation, timestamp AS first_exposure_at, traits
    FROM ranked_exposures
    WHERE exposure_rank = 1
      AND variation_count = 1
      AND variation = ANY($3::text[])
)
"""

ANCHOR_TRAITS_SQL = """
cohort AS (
    SELECT c.identifier,
           c.variation,
           c.first_exposure_at,
           COALESCE((c.traits::jsonb ->> $4::text)::numeric, 0.0) AS covariate,
           COUNT(o.identifier)::numeric AS outcome_count,
           COALESCE(SUM(CASE WHEN o.identifier IS NULL THEN 0.0 ELSE COALESCE(NULLIF(o.value, '')::numeric, 1.0) END), 0.0) AS outcome_sum
    FROM clean_exposures c
    LEFT JOIN flagsmith_events o
      ON o.environment_key = $1
     AND o.event = $5::text
     AND o.identifier = c.identifier
     AND o.timestamp >= c.first_exposure_at
    GROUP BY c.identifier, c.variation, c.first_exposure_at, c.traits
),
metric_rows AS (
    SELECT cohort.identifier,
           cohort.variation,
           cohort.covariate,
           CASE
               WHEN $6::text = 'rate' THEN CASE WHEN cohort.outcome_count > 0 THEN 1.0 ELSE 0.0 END
               WHEN $6::text = 'count' THEN cohort.outcome_count
               ELSE cohort.outcome_sum
           END AS raw_outcome
    FROM cohort
)
"""

CUPED_SQL = """
cuped_rows AS (
    SELECT metric_rows.*,
           COALESCE(COVAR_SAMP(metric_rows.raw_outcome, metric_rows.covariate) OVER () / NULLIF(VAR_SAMP(metric_rows.covariate) OVER (), 0.0), 0.0) AS theta,
           AVG(metric_rows.covariate) OVER () AS mean_covariate
    FROM metric_rows
),
adjusted_rows AS (
    SELECT cuped_rows.identifier,
           cuped_rows.variation,
           cuped_rows.covariate,
           cuped_rows.raw_outcome,
           CASE
               WHEN $7::boolean THEN cuped_rows.raw_outcome - cuped_rows.theta * (cuped_rows.covariate - cuped_rows.mean_covariate)
               ELSE cuped_rows.raw_outcome
           END AS adjusted_outcome
    FROM cuped_rows
)
"""

AGGREGATE_SQL = """
SELECT adjusted_rows.variation,
       COUNT(*)::integer AS n_identities,
       AVG(adjusted_rows.raw_outcome) AS unadjusted_value,
       AVG(adjusted_rows.adjusted_outcome) AS value,
       VAR_SAMP(adjusted_rows.raw_outcome) AS unadjusted_variance,
       VAR_SAMP(adjusted_rows.adjusted_outcome) AS adjusted_variance,
       CASE
           WHEN COALESCE(VAR_SAMP(adjusted_rows.raw_outcome), 0.0) > 0.0
           THEN GREATEST(0.0, 1.0 - VAR_SAMP(adjusted_rows.adjusted_outcome) / VAR_SAMP(adjusted_rows.raw_outcome))
           ELSE 0.0
       END AS variance_reduction,
       (SELECT MAX(flagsmith_events.collected_at) FROM flagsmith_events WHERE flagsmith_events.environment_key = $1) AS data_as_of
FROM adjusted_rows
GROUP BY adjusted_rows.variation
ORDER BY adjusted_rows.variation
"""


def emit_clean_exposures(plan: SemanticPlan) -> tuple[str, list[Any]]:
    return CLEAN_EXPOSURES_SQL.strip(), [
        plan.scope.environment_key,
        plan.scope.feature_name,
        list(plan.variations),
    ]


def emit_anchor_pre_treatment_traits(plan: SemanticPlan) -> tuple[str, list[Any]]:
    covariate = plan.covariates[0] if plan.covariates else ""
    return ANCHOR_TRAITS_SQL.strip(), [plan.scope.environment_key, covariate, plan.metric.event]


def emit_cuped_adjust(plan: SemanticPlan) -> tuple[str, list[Any]]:
    return CUPED_SQL.strip(), [Operator.CUPED_ADJUST in plan.operators]


def emit_cohort_aggregate(plan: SemanticPlan) -> tuple[str, list[Any]]:
    return AGGREGATE_SQL.strip(), [plan.scope.environment_key, plan.metric.aggregation.value]


def compile_plan(plan: SemanticPlan) -> tuple[str, list[Any]]:
    if Operator.CLEAN_EXPOSURES not in plan.operators:
        raise ValueError("clean_exposures is required before any cohort operator")
    if Operator.CUPED_ADJUST in plan.operators and not plan.covariates:
        raise ValueError("cuped_adjust requires a pre-treatment covariate")

    covariate = plan.covariates[0] if plan.covariates else ""
    ctes = f"{CLEAN_EXPOSURES_SQL.strip()},\n{ANCHOR_TRAITS_SQL.strip()},\n{CUPED_SQL.strip()}"
    sql = f"WITH\n{ctes}\n{AGGREGATE_SQL.strip()}"
    if ";" in sql:
        raise ValueError("compiled output must be exactly one statement")
    params: list[Any] = [
        plan.scope.environment_key,
        plan.scope.feature_name,
        list(plan.variations),
        covariate,
        plan.metric.event,
        plan.metric.aggregation.value,
        Operator.CUPED_ADJUST in plan.operators,
    ]
    return sql, params


def compile(plan: SemanticPlan) -> tuple[str, list[Any]]:
    return compile_plan(plan)
