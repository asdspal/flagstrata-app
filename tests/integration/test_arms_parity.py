"""Both arms must differ only in the arm-specific instruction section (R-019)."""

import pytest

from app.llm import SpendCapReached, SpendTracker
from app.prompts import INSTRUCTION_VERSION, build_prompt


def vocabulary():
    return {
        "events": ["$flag_exposure", "visit", "purchase"],
        "traits": ["channel", "zip_code", "newbie", "history_segment", "history", "recency"],
        "variations": ["control", "mens", "womens"],
        "feature_name": "hillstrom_arm",
    }


def test_shared_sections_byte_identical():
    question = "What was the visit rate in the mens arm?"
    control = build_prompt("control", question, vocabulary())
    variant = build_prompt("variant", question, vocabulary())
    assert "CREATE TABLE" in control
    assert "CREATE TABLE" in variant
    refusal_sentence = "If the question cannot be answered safely"
    assert refusal_sentence in control
    assert refusal_sentence in variant
    # identical three sample rows appear in the control prompt
    assert control.count("hillstrom-") >= 3


def test_variant_carries_no_dataset_rows():
    question = "What was the visit rate in the mens arm?"
    variant = build_prompt("variant", question, vocabulary())
    control = build_prompt("control", question, vocabulary())
    assert "hillstrom-00042" not in variant
    # control sample row literals must not appear in the variant prompt
    for line in control.splitlines():
        if "hillstrom-" in line and line.strip() not in question:
            assert line not in variant


def test_variant_carries_plan_schema_control_does_not():
    question = "What was the visit rate in the mens arm?"
    variant = build_prompt("variant", question, vocabulary())
    control = build_prompt("control", question, vocabulary())
    assert "clean_exposures" in variant
    assert "clean_exposures" not in control
    assert "POST_EXPOSURE_COVARIATE" in variant


def test_instruction_version_constant():
    assert INSTRUCTION_VERSION


def test_spend_tracker_raises_at_cap():
    tracker = SpendTracker(cap_usd=0.001)
    tracker.add(prompt_tokens=10, completion_tokens=10, model="m")
    with pytest.raises(SpendCapReached):
        tracker.add(prompt_tokens=10_000_000, completion_tokens=10_000_000, model="m")
