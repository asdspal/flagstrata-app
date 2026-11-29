import pytest

from app.config import Settings
from app.emit import compile_plan
from app.executor import (
    NotReadOnlyError,
    RowCapExceededError,
    StatementTimeoutError,
    fetch_readonly,
    validate_readonly_statement,
)
from app.plan import SemanticPlan


def plan(aggregation="rate", operators=None):
    return SemanticPlan.model_validate(
        {
            "schema_version": "1",
            "scope": {"environment_key": "env123", "feature_name": "hillstrom_arm"},
            "operators": operators or ["cohort_aggregate", "clean_exposures"],
            "variations": ["mens"],
            "metric": {"event": "visit", "aggregation": aggregation},
            "covariates": [],
            "filters": [],
        }
    )


def test_compile_composes_one_statement_in_fixed_order():
    sql, params = compile_plan(plan())
    assert sql.startswith("WITH\n")
    assert ";" not in sql
    assert validate_readonly_statement(sql) == sql
    assert sql.index("clean_exposures AS") < sql.index("cohort AS") < sql.index("adjusted_rows AS")
    assert params[5] == "rate"
    assert len(params) == 7


def test_compile_binds_each_aggregation():
    assert compile_plan(plan("rate"))[1][5] == "rate"
    assert compile_plan(plan("count"))[1][5] == "count"
    assert compile_plan(plan("mean"))[1][5] == "mean"


@pytest.mark.asyncio
async def test_executor_raises_typed_timeout():
    settings = Settings(sql_statement_timeout_ms=50)
    with pytest.raises(StatementTimeoutError):
        await fetch_readonly("SELECT pg_sleep(0.5)", settings=settings)


@pytest.mark.asyncio
async def test_executor_raises_typed_row_cap():
    settings = Settings(sql_row_cap=2)
    with pytest.raises(RowCapExceededError):
        await fetch_readonly("SELECT * FROM generate_series(1, 10)", settings=settings)


@pytest.mark.asyncio
async def test_executor_refuses_non_select():
    with pytest.raises(NotReadOnlyError):
        await fetch_readonly("DELETE FROM flagsmith_events")
