import os

import httpx


def test_flagsmith_stack_reports_experimentation_enabled():
    base_url = os.environ.get("FLAGSMITH_API_URL", "http://localhost:8000")
    response = httpx.get(f"{base_url}/version/", timeout=5.0)
    response.raise_for_status()
    payload = response.json()
    assert payload["experimentation_enabled"] is True
    assert payload["is_saas"] is False
    assert payload["image_tag"] == "2.295.2"
