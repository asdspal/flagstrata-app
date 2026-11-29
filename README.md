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

## One-command smoke

```sh
bash scripts/acceptance.sh --smoke
```

The command brings up the local Flagsmith stack, creates or reuses the local setup, seeds the M0 fixture, starts the API, posts one question and prints `SMOKE OK` as its last line. This host uses `APP_PORT=18080` because port 8080 is already occupied.

## Compiler boundary

`POST /ask` now uses the closed semantic-plan path. The validator returns typed `409` refusals for scope mismatches, unknown metrics, unsupported operator compositions and post-exposure conditioning; a refusal contains no `sql` key. Accepted plans compile deterministically in `app/emit.py` to one read-only PostgreSQL statement with bound parameters, earliest-exposure deduplication, multi-variation quarantine, inclusive post-exposure attribution and optional SQL-side CUPED adjustment. Every accepted or refused turn is persisted for audit.
