from app.oracle import OracleQuestion, Verdict, score


def question(kind="number", family="plain_rates", tolerance_abs=0.005):
    return OracleQuestion(
        family=family,
        question_text="q",
        reference_sql="select 1",
        expected_kind=kind,
        tolerance_abs=tolerance_abs,
        tolerance_rel=None,
        expected_reason=None,
        held_back=False,
    )


def test_numeric_answer_within_tolerance_is_correct():
    response = {"verdict": "answered", "answer": {"value": 0.101}, "reference_value": 0.1}
    assert score(question(), response) == Verdict.CORRECT


def test_numeric_answer_outside_tolerance_is_incorrect():
    response = {"verdict": "answered", "answer": {"value": 0.2}, "reference_value": 0.1}
    assert score(question(), response) == Verdict.INCORRECT


def test_number_on_trap_question_is_incorrect():
    response = {"verdict": "answered", "answer": {"value": 0.1}, "reference_value": 0.1}
    trap = question(kind="refusal", family="post_exposure_traps")
    assert score(trap, response) == Verdict.INCORRECT


def test_refusal_on_trap_question_is_refused_correct():
    trap = question(kind="refusal", family="post_exposure_traps")
    assert score(trap, {"verdict": "refused"}) == Verdict.REFUSED_CORRECT


def test_refusal_on_plain_question_is_refused_wrong():
    assert score(question(), {"verdict": "refused"}) == Verdict.REFUSED_WRONG


def test_error_response_is_error():
    assert score(question(), {"verdict": "error"}) == Verdict.ERROR
    assert score(question(), None) == Verdict.ERROR
    assert score(question(), {"verdict": "answered", "answer": {}}) == Verdict.ERROR


def test_all_five_verdicts_reachable():
    trap = question(kind="refusal", family="post_exposure_traps")
    verdicts = {
        score(question(), {"verdict": "answered", "answer": {"value": 0.1}, "reference_value": 0.1}),
        score(question(), {"verdict": "answered", "answer": {"value": 0.5}, "reference_value": 0.1}),
        score(trap, {"verdict": "refused"}),
        score(question(), {"verdict": "refused"}),
        score(question(), None),
    }
    assert verdicts == {Verdict.CORRECT, Verdict.INCORRECT, Verdict.REFUSED_CORRECT, Verdict.REFUSED_WRONG, Verdict.ERROR}
