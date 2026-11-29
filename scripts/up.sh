#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
if [[ -f .env ]]; then
  set -a
  # shellcheck disable=SC1091
  . ./.env
  set +a
fi

docker compose -f compose/docker-compose.yml up -d

for attempt in $(seq 1 90); do
  if curl -fsS "${FLAGSMITH_API_URL:-http://localhost:8000}/version/" >/dev/null 2>&1; then
    echo "Flagsmith is up"
    exit 0
  fi
  sleep 2
done

echo "Flagsmith did not become healthy; container logs follow" >&2
docker compose -f compose/docker-compose.yml logs --tail=120 >&2 || true
exit 1
