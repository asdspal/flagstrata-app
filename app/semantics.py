"""Dataset-plane semantic profile loading."""

from __future__ import annotations

import json
from pathlib import Path

from app.validate import ValidationContext

ROOT = Path(__file__).resolve().parents[1]


def load_hillstrom_context() -> ValidationContext:
    path = ROOT / "config" / "hillstrom_semantics.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    return ValidationContext(
        post_exposure_events=frozenset(payload["post_exposure_events"]),
        pre_exposure_traits=frozenset(payload["pre_exposure_traits"]),
        known_metric_events=frozenset(payload["known_metric_events"]),
        enabled_operators=frozenset(payload["enabled_operators"]),
    )
