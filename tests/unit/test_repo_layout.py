import importlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_app_package_importable():
    module = importlib.import_module("app")
    assert module.__file__ is not None


def test_required_layout_exists():
    required = [
        "app/__init__.py",
        "requirements.txt",
        "requirements-dev.txt",
        "LICENSE",
        ".gitignore",
        ".github/workflows/ci.yml",
        "compose",
        "data",
        "docs",
        "scripts",
        "tests",
        "ui",
    ]
    missing = [path for path in required if not (ROOT / path).exists()]
    assert not missing, f"missing required paths: {missing}"
