#!/usr/bin/env bash
set -Eeuo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

command -v python3 >/dev/null || { echo "ERROR: python3 is required" >&2; exit 1; }
command -v npm >/dev/null || { echo "ERROR: npm is required" >&2; exit 1; }

if [[ ! -d "$ROOT/.venv" ]]; then
  python3 -m venv "$ROOT/.venv"
fi
"$ROOT/.venv/bin/python" -m pip install -r "$ROOT/requirements.txt"

if [[ ! -d "$ROOT/source-code/frontend/node_modules" ]]; then
  (cd "$ROOT/source-code/frontend" && npm ci)
fi

if [[ ! -f "$ROOT/.env" ]]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  echo "Created .env from the template. Configure the SSH identity and random API tokens before starting."
fi
if [[ ! -f "$ROOT/source-code/frontend/.env.local" ]]; then
  cp "$ROOT/source-code/frontend/.env.example" "$ROOT/source-code/frontend/.env.local"
  echo "Created source-code/frontend/.env.local. Set VITE_API_TARGET to the local backend URL."
fi
echo "Dependencies installed. Review both environment files; placeholders intentionally fail closed."
