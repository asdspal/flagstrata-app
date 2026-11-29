import httpx
import pytest

from app.config import get_settings
from app.main import app


async def post_question(question: str) -> httpx.Response:
    settings = get_settings()
    payload = {
        "environment_key": settings.flagsmith_hillstrom_env_key,
        "feature_name": settings.hillstrom_flag_name,
        "question": question,
        "identity_key": "sess-refusal-test",
        "arm": "variant",
    }
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        return await client.post("/ask", json=payload)


@pytest.mark.asyncio
async def test_post_exposure_covariate_refusal_envelope():
    response = await post_question("What was the purchase rate among visitors in the mens arm?")
    assert response.status_code == 409, response.text
    body = response.json()
    assert body["verdict"] == "refused"
    assert body["reason_code"] == "POST_EXPOSURE_COVARIATE"
    assert body["named_variable"] == "visit"
    assert body["audit"]
    assert "sql" not in body


@pytest.mark.asyncio
async def test_scope_mismatch_refusal_envelope():
    response = await post_question("In the meta environment, what was the visit rate in the mens arm?")
    assert response.status_code == 409, response.text
    body = response.json()
    assert body["reason_code"] == "SCOPE_MISMATCH"
    assert body["named_variable"] == "environment_key"
    assert "sql" not in body


@pytest.mark.asyncio
async def test_unsupported_operator_refusal_envelope():
    response = await post_question("Using cuped adjust, what was the visit rate in the mens arm?")
    assert response.status_code == 409, response.text
    body = response.json()
    assert body["reason_code"] == "UNSUPPORTED_OPERATOR"
    assert body["named_variable"] == "cuped_adjust"
    assert "sql" not in body


@pytest.mark.asyncio
async def test_unknown_metric_refusal_envelope():
    response = await post_question("What was the frobnicate rate in the mens arm?")
    assert response.status_code == 409, response.text
    body = response.json()
    assert body["reason_code"] == "UNKNOWN_METRIC"
    assert body["named_variable"] == "frobnicate"
    assert "sql" not in body
