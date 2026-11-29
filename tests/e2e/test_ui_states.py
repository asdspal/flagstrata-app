"""The built UI is served from the API origin with token properties and state panels (R-032)."""

import httpx


def test_index_served_with_tokens_and_states():
    response = httpx.get("http://localhost:18080/", timeout=5)
    assert response.status_code == 200
    html = response.text
    for state in ("state-empty", "state-loading", "state-success", "state-refusal", "state-error"):
        assert state in html
    css = httpx.get("http://localhost:18080/static/tokens.css", timeout=5).text
    assert "--color" in css
    assert "prefers-color-scheme" in css


def test_refusal_and_error_distinguishable_without_colour():
    html = httpx.get("http://localhost:18080/", timeout=5).text
    assert "No number is shown" in html
    assert "could not be answered" in html


def test_serving_pill_and_experiment_link():
    html = httpx.get("http://localhost:18080/", timeout=5).text
    assert "sql_compiler_mode" in html
    config = httpx.get("http://localhost:18080/api/config", timeout=5).json()
    assert config["environment_key"]
    assert "experiment" in config["experiment_url"]
