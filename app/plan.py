"""Closed semantic-plan schema."""

from __future__ import annotations

import json
import re
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

IDENTIFIER_PATTERN = r"^[A-Za-z_][A-Za-z0-9_]{0,63}$"
Identifier = Annotated[str, StringConstraints(pattern=IDENTIFIER_PATTERN)]
FilterScalar = str | int | float | bool
FilterValue = FilterScalar | Annotated[list[FilterScalar], Field(min_length=1)]
_SAFE_IDENTIFIER = re.compile(IDENTIFIER_PATTERN)


class ClosedModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Operator(StrEnum):
    CLEAN_EXPOSURES = "clean_exposures"
    ANCHOR_PRE_TREATMENT_TRAITS = "anchor_pre_treatment_traits"
    CUPED_ADJUST = "cuped_adjust"
    COHORT_AGGREGATE = "cohort_aggregate"


class Aggregation(StrEnum):
    RATE = "rate"
    COUNT = "count"
    MEAN = "mean"


class Scope(ClosedModel):
    environment_key: Identifier
    feature_name: Identifier


class Metric(ClosedModel):
    event: Identifier
    aggregation: Aggregation


class FilterOperator(StrEnum):
    EQ = "eq"
    NE = "ne"
    LT = "lt"
    LTE = "lte"
    GT = "gt"
    GTE = "gte"
    IN = "in"


class PlanFilter(ClosedModel):
    variable: Identifier
    op: FilterOperator
    value: FilterValue


class SemanticPlan(ClosedModel):
    schema_version: Literal["1"]
    scope: Scope
    operators: list[Operator] = Field(min_length=1)
    variations: list[Identifier] = Field(min_length=1)
    metric: Metric
    covariates: list[Identifier] = Field(default_factory=list)
    filters: list[PlanFilter] = Field(default_factory=list)
    group_by: list[Identifier] = Field(default_factory=list)


def strip_code_fence(raw: str) -> str:
    text = raw.strip()
    if not text.startswith("```"):
        return text
    lines = text.splitlines()
    if len(lines) >= 2 and lines[-1].strip() == "```":
        return "\n".join(lines[1:-1]).strip()
    return text


def parse_plan(raw: str) -> SemanticPlan:
    text = strip_code_fence(raw)
    return SemanticPlan.model_validate(json.loads(text))


def is_safe_identifier(value: str) -> bool:
    return _SAFE_IDENTIFIER.fullmatch(value) is not None
