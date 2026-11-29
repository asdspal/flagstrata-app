#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p .run

echo "[stage] python environment"
if [[ ! -x .venv/bin/python ]]; then
  if command -v uv >/dev/null 2>&1; then
    uv venv .venv
    uv pip install --python .venv/bin/python -r requirements.txt -r requirements-dev.txt
  else
    python3 -m venv .venv
    .venv/bin/pip install -q -r requirements.txt -r requirements-dev.txt
  fi
fi

if [[ ! -f .env ]]; then
  cp .env.example .env
  echo "created .env from .env.example - fill in LLM_API_KEY and re-run if the smoke question fails" >&2
fi

bash scripts/up.sh

set -a
# shellcheck disable=SC1091
. ./.env
set +a

.venv/bin/python -m app.jobs.bootstrap_admin

# the freshly written admin token can take a moment to authenticate; wait for it
set -a
# shellcheck disable=SC1091
. ./.env
set +a
for attempt in $(seq 1 30); do
  if curl -fsS -H "Authorization: Token ${FLAGSMITH_ADMIN_TOKEN}" "${FLAGSMITH_API_URL}/api/v1/organisations/" >/dev/null 2>&1; then
    break
  fi
  if [[ "$attempt" == 30 ]]; then
    echo "admin token did not authenticate in time" >&2
    exit 1
  fi
  sleep 1
done

.venv/bin/python -m app.jobs.setup

# setup writes the two environment keys into .env, so reload before seeding or posting.
set -a
# shellcheck disable=SC1091
. ./.env
set +a

.venv/bin/python scripts/install_events_view.py
.venv/bin/python scripts/install_product_schema.py
.venv/bin/python -m app.jobs.seed_skeleton

APP_PORT="${APP_PORT:-18080}"
APP_HOST="${APP_HOST:-127.0.0.1}"
pid_file=.run/uvicorn.pid
if [[ -f "$pid_file" ]]; then
  old_pid=$(cat "$pid_file")
  if [[ -n "$old_pid" ]] && kill -0 "$old_pid" 2>/dev/null; then
    kill "$old_pid" 2>/dev/null || true
    for _ in $(seq 1 20); do
      kill -0 "$old_pid" 2>/dev/null || break
      sleep 0.2
    done
  fi
fi

nohup .venv/bin/uvicorn app.main:app --host "$APP_HOST" --port "$APP_PORT" > .run/uvicorn.log 2>&1 &
echo $! > "$pid_file"

for attempt in $(seq 1 60); do
  if curl -fsS "http://${APP_HOST}:${APP_PORT}/healthz" >/dev/null 2>&1; then
    break
  fi
  if [[ "$attempt" == 60 ]]; then
    echo "API did not become healthy; uvicorn log follows" >&2
    cat .run/uvicorn.log >&2 || true
    exit 1
  fi
  sleep 1
done

if [[ "${1:-}" == "--full" ]]; then
  echo "[full] loading the pinned Hillstrom cohort"
  .venv/bin/python -m app.jobs.load
  echo "[full] validating the oracle against the product schema"
  .venv/bin/python -m app.jobs.oracle_check
fi

APP_HOST="$APP_HOST" APP_PORT="$APP_PORT" .venv/bin/python - <<'PY'
import json
import os
import urllib.request

host = os.environ["APP_HOST"]
port = os.environ["APP_PORT"]
env = {}
for line in open(".env", encoding="utf-8"):
    if line and not line.startswith("#") and "=" in line:
        key, value = line.rstrip("\n").split("=", 1)
        env[key] = value
payload = {
    "environment_key": env["FLAGSMITH_HILLSTROM_ENV_KEY"],
    "feature_name": env.get("HILLSTROM_FLAG_NAME", "hillstrom_arm"),
    "question": "What was the visit rate in the mens arm?",
    "identity_key": "sess-0001",
    "arm": "variant",
}
request = urllib.request.Request(
    f"http://{host}:{port}/ask",
    data=json.dumps(payload).encode(),
    headers={"content-type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(request, timeout=10) as response:
    body = json.loads(response.read().decode())
assert "answer" in body, body
assert body["answer"]["value"] is not None, body
print({"answer_value": body["answer"]["value"], "rows_returned": body.get("rows_returned")})
PY

if [[ "${1:-}" == "--smoke" ]]; then
  echo "SMOKE OK"
  exit 0
fi

if [[ "${1:-}" == "--full" ]]; then
  echo "[full] probing the UI"
  curl -fsS "http://${APP_HOST}:${APP_PORT}/" | grep -q sql_compiler_mode
  echo "ACCEPTANCE OK"
else
  echo "FlagStrata is up at http://${APP_HOST}:${APP_PORT}/"
fi
