#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

docker compose exec   -e IMP_ALLOW_DEMO_RESET=true   backend   python -m app.gui_demo reset
