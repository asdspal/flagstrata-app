import httpx
import pytest

from app.config import get_settings
from app.main import app


@pytest.mark.asyncio
async def test_post_ask_returns_number_interval_sql_and_audit():
    settings = get_settings()
    payload = {
        "environment_key": settings.flagsmith_hillstrom_env_key,
        "feature_name": settings.hillstrom_flag_name,
        "question": "What was the visit rate in the mens arm?",
        "identity_key": "sess-0001",
    }
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as client:
        response = await client.post("/ask", json=payload)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["answer"]["value"] is not None
    assert isinstance(body["answer"]["value"], (int, float))
    assert body["interval"]["level"] == 0.95
    assert body["sql"]
    assert body["audit"]
    assert body["correlation_id"]
