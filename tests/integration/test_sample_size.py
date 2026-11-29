"""R-024: two same-seed loads produce identical digests; the flag raises the cohort to full size."""

import json
import subprocess
import uuid

import pytest

from tests.integration.fixture_helpers import create_events_environment


def run_load(*args: str) -> dict:
    result = subprocess.run(
        [".venv/bin/python", "-m", "app.jobs.load", *args],
        capture_output=True,
        text=True,
        check=True,
        timeout=560,
    )
    return json.loads(result.stdout.strip().splitlines()[-1])


@pytest.mark.parametrize("run", ["a", "b"])
def test_same_seed_loads_produce_identical_digest(run, recorded_digests):
    env_key = create_events_environment(f"determinism-{run}-{uuid.uuid4().hex[:8]}")
    payload = run_load("--sample-size", "500", "--environment-key", env_key)
    assert payload["rejected"] == 0
    assert payload["exposures"] == 500
    recorded_digests[run] = payload["digest"]


@pytest.fixture(scope="module")
def recorded_digests():
    return {}


def test_digests_match_across_loads(recorded_digests):
    assert recorded_digests.get("a") is not None
    assert recorded_digests["a"] == recorded_digests["b"]


def test_full_cohort_flag_returns_all_rows():
    payload = run_load("--sample-size", "64000", "--dry-run")
    assert payload["sample_size"] == 64000
    assert payload["full_cohort_available"] is True


def test_default_sample_size_is_configured():
    payload = run_load("--dry-run")
    assert payload["sample_size"] == 8000
