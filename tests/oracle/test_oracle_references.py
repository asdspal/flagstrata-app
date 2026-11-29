from pathlib import Path

import pytest

from app.oracle import QUESTIONS_PATH, load


def test_oracle_file_exists():
    assert Path(QUESTIONS_PATH).exists()


def test_structure_counts_and_held_back():
    oracle = load()
    assert 60 <= len(oracle.questions) <= 80
    families = sorted({question.family for question in oracle.questions})
    assert len(families) == 6
    held_back = {question.family for question in oracle.questions if question.held_back}
    assert held_back == {oracle.held_back_family}
    assert len(held_back) == 1
    for question in oracle.questions:
        assert question.reference_sql.strip()
        assert question.expected_kind in ("number", "refusal")
        if question.expected_kind == "number":
            assert question.tolerance_abs is not None or question.tolerance_rel is not None
        else:
            assert "refusal" in question.reference_sql


def test_reference_sql_is_hand_written_not_emitted():
    # the emitter never produces a bare 'answer' column; hand-written references do
    oracle = load()
    numeric = [q for q in oracle.questions if q.expected_kind == "number"]
    assert numeric
    assert all("answer" in question.reference_sql for question in numeric)


def test_held_back_excluded_from_development():
    oracle = load()
    assert all(not question.held_back for question in oracle.development)
    assert len(oracle.development) < len(oracle.questions)
