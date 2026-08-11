#!/usr/bin/env bash
# Start Ad Lens: backend on :8000, frontend on :5173.
#
#   ./run.sh
#
# Safe to re-run — it only installs what is missing and never overwrites .env.
set -euo pipefail

# Job control, so each server becomes its own process group and can be stopped
# as a group. Without it, killing the launcher orphans the child it spawned and
# the port stays occupied.
set -m

cd "$(dirname "$0")"

need() {
  command -v "$1" >/dev/null 2>&1 || { echo "Missing $1 — install it first."; exit 1; }
}
need python3
need npm

# .env: create from the example only if it isn't already there. Your keys stay put.
if [ ! -f .env ]; then
  cp .env.example .env
  echo "Created .env from .env.example — add your keys to it when you have them."
fi

if [ ! -d .venv ]; then
  echo "Creating the Python environment…"
  python3 -m venv .venv
fi
./.venv/bin/pip install -q -r backend/requirements.txt

if [ ! -d frontend/node_modules ]; then
  echo "Installing frontend packages…"
  (cd frontend && npm install --silent)
fi

# Stop both servers together, however this script exits.
pids=()
cleanup() {
  trap - EXIT INT TERM
  for pid in "${pids[@]:-}"; do
    # Whole group first: uvicorn --reload and vite both spawn children that
    # would otherwise survive and keep holding the port.
    kill -- -"$pid" 2>/dev/null || kill "$pid" 2>/dev/null || true
  done
}
trap cleanup EXIT INT TERM

(cd backend && exec ../.venv/bin/uvicorn app.main:app --port 8000 --reload) &
pids+=($!)

# Wait for the API before opening the UI, so the first screen is never a
# connection error.
for _ in $(seq 1 40); do
  if curl -fsS http://127.0.0.1:8000/health >/dev/null 2>&1; then break; fi
  sleep 0.5
done

configured=$(curl -fsS http://127.0.0.1:8000/health 2>/dev/null || echo '')
case "$configured" in
  *'"scraper_configured":false'*)
    echo
    echo "No APIFY_TOKEN yet — search will use the bundled sample of 24 ads."
    echo "Add your keys to .env and restart for live Ad Library results."
    ;;
esac

echo
echo "  Ad Lens → http://localhost:5173"
echo "  API     → http://127.0.0.1:8000/health"
echo "  Ctrl-C to stop both."
echo

# vite directly rather than through `npm run dev`: one less process layer
# between this script and the server it has to stop.
(cd frontend && exec ./node_modules/.bin/vite) &
pids+=($!)

wait
