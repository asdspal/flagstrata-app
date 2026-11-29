#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
if [[ $# -gt 0 ]]; then
  if git remote get-url origin >/dev/null 2>&1; then
    echo "origin already set; refusing to replace it" >&2
    exit 1
  fi
  git remote add origin "$1"
fi

url=$(git remote get-url origin)
echo "remote_url=$url"
if git push --dry-run origin HEAD; then
  echo "dry_run_exit=0"
else
  code=$?
  echo "dry_run_exit=$code" >&2
  exit "$code"
fi
