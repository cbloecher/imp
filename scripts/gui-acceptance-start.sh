#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

export IMP_BUILD_COMMIT="${IMP_BUILD_COMMIT:-$(git rev-parse --short=12 HEAD)}"
export IMP_BUILD_TIME="${IMP_BUILD_TIME:-$(date -u +%Y-%m-%dT%H:%M:%SZ)}"

docker compose up --build -d

echo "Warte auf IMP Backend ..."
for _ in $(seq 1 60); do
  if curl -fsS "http://127.0.0.1:${BACKEND_PORT:-8000}/health" >/dev/null 2>&1; then
    break
  fi
  sleep 1
done

curl -fsS "http://127.0.0.1:${BACKEND_PORT:-8000}/health" >/dev/null

docker compose exec   -e IMP_ALLOW_DEMO_RESET=true   backend   python -m app.gui_demo reset

echo
echo "IMP GUI-Abnahme ist vorbereitet:"
echo "  Frontend: http://127.0.0.1:${FRONTEND_PORT:-5173}"
echo "  Backend:  http://127.0.0.1:${BACKEND_PORT:-8000}"
echo "  Build:    $IMP_BUILD_COMMIT · $IMP_BUILD_TIME"
echo
echo "Erneuter Demo-Reset:"
echo "  bash scripts/gui-demo-reset.sh"
