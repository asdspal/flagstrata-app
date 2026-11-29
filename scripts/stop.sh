#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
if [[ -f .run/uvicorn.pid ]]; then
  pid=$(cat .run/uvicorn.pid)
  if [[ -n "$pid" ]] && kill -0 "$pid" 2>/dev/null; then
    kill "$pid" 2>/dev/null || true
  fi
  rm -f .run/uvicorn.pid
fi

compose_args=(down)
if [[ "${1:-}" == "--volumes" ]]; then
  compose_args=(down -v)
fi

set -a
# shellcheck disable=SC1091
if [[ -f .env ]]; then . ./.env; fi
set +a

docker compose -f compose/docker-compose.yml "${compose_args[@]}"
