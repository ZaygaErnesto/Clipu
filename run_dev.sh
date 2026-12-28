#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

if [[ -x "$ROOT/.venv/bin/python" ]]; then
  PY="$ROOT/.venv/bin/python"
elif [[ -x "$ROOT/venv/bin/python" ]]; then
  PY="$ROOT/venv/bin/python"
else
  PY="python3"
fi

echo "Menjalankan ClipU Web Studio..."
echo "  Python env  : $PY"
echo "  Backend API : http://127.0.0.1:8000/docs"
echo "  Web Studio  : http://localhost:5173"
echo ""

(cd "$ROOT" && "$PY" -m uvicorn backend.main:app --reload --reload-dir backend --reload-dir clipu --port 8000) &
BACK_PID=$!

(cd "$ROOT/frontend" && npm run dev) &
FRONT_PID=$!

cleanup() {
  echo ""
  echo "Menghentikan ClipU Web Studio..."
  kill "$BACK_PID" "$FRONT_PID" 2>/dev/null || true
}
trap cleanup INT TERM EXIT

wait "$BACK_PID" "$FRONT_PID"
