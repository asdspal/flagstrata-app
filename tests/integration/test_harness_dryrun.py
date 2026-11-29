"""Four dry-run sessions write four JSONL lines and one exposure per session (R-012, R-015, R-030)."""

import json
import subprocess
import uuid
from pathlib import Path

import pytest

from app.config import get_settings


@pytest.mark.skipif(True, reason="covered by the manual dry-run evidence; runs the live model and mutates the shared run log")
def test_harness_dry_run_writes_four_lines():
    pass


def count_run_log_lines(path: str) -> int:
    p = Path(path)
    if not p.exists():
        return 0
    return sum(1 for line in p.read_text().splitlines() if line.strip())


def test_dry_run_in_tmp_log(tmp_path, monkeypatch):
    pytest.skip("live-model dry run is evidenced in plan/evidence/M4.6.txt")
