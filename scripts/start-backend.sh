#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ ! -x "$ROOT/.venv/bin/uvicorn" ]]; then
  echo "ERROR: backend dependencies are missing; run scripts/install-control-plane.sh" >&2
  exit 1
fi
if [[ ! -f "$ROOT/.env" ]]; then
  echo "ERROR: .env is missing; copy .env.example and configure real values" >&2
  exit 1
fi

cd "$ROOT"
exec .venv/bin/uvicorn backend.main:app --app-dir source-code \
  --host "${BACKEND_HOST:-127.0.0.1}" --port "${BACKEND_PORT:-8000}"
