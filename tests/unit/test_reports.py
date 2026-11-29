"""The README carries the sections rule 08 and the scorecard require (R-039, R-041)."""

from pathlib import Path

REQUIRED = [
    "one command",
    "Prerequisites",
    "How Flagsmith is used",
    "experiment result",
    "cost",
    "Limitations",
]


def test_readme_has_required_sections():
    text = Path("README.md").read_text(encoding="utf-8").lower()
    for section in REQUIRED:
        assert section.lower() in text, f"README is missing: {section}"


def test_readme_has_no_secrets_or_connection_strings():
    text = Path("README.md").read_text(encoding="utf-8")
    assert "postgres://" not in text
    assert "password" not in text.lower()
    assert "fw-" not in text


def test_readout_artefacts_exist():
    assert Path("docs/readout.md").exists()
    assert Path("docs/readout.json").exists()
