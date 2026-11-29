# FlagStrata

Local web app plus CLI jobs over a self-hosted Flagsmith experiment.

The implementation is being built milestone-by-milestone from the locked plan in
`../workspace/flagstrata/3_implementation/` on the development machine. The public
repository decision is intentionally deferred, so this checkout currently has no
remote.

## Bootstrap

```sh
python3.14 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install -r requirements.txt -r requirements-dev.txt
```

## Gates

```sh
.venv/bin/ruff check app tests scripts
.venv/bin/mypy app
.venv/bin/python -m pytest tests/unit tests/integration -q
```
