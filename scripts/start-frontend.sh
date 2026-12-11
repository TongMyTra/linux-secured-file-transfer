#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ ! -x "$ROOT/source-code/frontend/node_modules/.bin/vite" ]]; then
  echo "ERROR: frontend dependencies are missing; run scripts/install-control-plane.sh" >&2
  exit 1
fi
if [[ ! -f "$ROOT/source-code/frontend/.env.local" ]]; then
  echo "ERROR: frontend .env.local is missing; run scripts/install-control-plane.sh" >&2
  exit 1
fi

cd "$ROOT/source-code/frontend"
exec npm run dev -- --host "${FRONTEND_HOST:-127.0.0.1}" --port "${FRONTEND_PORT:-5173}"
