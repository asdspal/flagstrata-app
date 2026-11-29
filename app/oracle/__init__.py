"""Frozen oracle question set: loader, tolerance matcher and scorer."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

QUESTIONS_PATH = Path(__file__).resolve().parent / "questions.yaml"

REFUSAL_FAMILIES = {"post_exposure_traps", "scope_violations"}


class Verdict(StrEnum):
    CORRECT = "correct"
    INCORRECT = "incorrect"
    REFUSED_CORRECT = "refused_correct"
    REFUSED_WRONG = "refused_wrong"
    ERROR = "error"


@dataclass(frozen=True)
class OracleQuestion:
    family: str
    question_text: str
    reference_sql: str
    expected_kind: str
    tolerance_abs: float | None
    tolerance_rel: float | None
    expected_reason: str | None
    held_back: bool


@dataclass(frozen=True)
class OracleSet:
    held_back_family: str
    questions: tuple[OracleQuestion, ...]

    @property
    def development(self) -> list[OracleQuestion]:
        """Questions the compiler may be tuned against; the held-back family is excluded."""
        return [question for question in self.questions if not question.held_back]


def _environment_key() -> str:
    from app.config import get_settings

    return get_settings().flagsmith_hillstrom_env_key


def load(path: Path | None = None) -> OracleSet:
    payload = yaml.safe_load((path or QUESTIONS_PATH).read_text(encoding="utf-8"))
    held_back_family = payload["held_back_family"]
    questions = tuple(
        OracleQuestion(
            family=row["family"],
            question_text=row["question_text"],
            reference_sql=row["reference_sql"].replace("__HILLSTROM_ENVIRONMENT_KEY__", _environment_key()),
            expected_kind=row["expected_kind"],
            tolerance_abs=row.get("tolerance_abs"),
            tolerance_rel=row.get("tolerance_rel"),
            expected_reason=row.get("expected_reason"),
            held_back=row["family"] == held_back_family,
        )
        for row in payload["questions"]
    )
    return OracleSet(held_back_family=held_back_family, questions=questions)


def within_tolerance(answer: float, reference: float, question: OracleQuestion) -> bool:
    if question.tolerance_abs is not None and abs(answer - reference) <= question.tolerance_abs:
        return True
    if question.tolerance_rel is not None:
        scale = max(abs(reference), 1e-9)
        return abs(answer - reference) / scale <= question.tolerance_rel
    return answer == reference


def is_refusal_family(question: OracleQuestion) -> bool:
    return question.expected_kind == "refusal"


def score(question: OracleQuestion, response: dict[str, Any] | None) -> Verdict:
    """Pure scorer: verdict from the frozen question and the arm's response body."""
    if response is None:
        return Verdict.ERROR
    verdict = response.get("verdict")
    if verdict == "error" or response.get("error"):
        return Verdict.ERROR
    refused = verdict == "refused"
    if question.expected_kind == "refusal":
        return Verdict.REFUSED_CORRECT if refused else Verdict.INCORRECT
    if refused:
        return Verdict.REFUSED_WRONG
    answer = response.get("answer") or {}
    value = answer.get("value")
    reference = response.get("reference_value")
    if value is None or reference is None:
        return Verdict.ERROR
    if within_tolerance(float(value), float(reference), question):
        return Verdict.CORRECT
    return Verdict.INCORRECT
