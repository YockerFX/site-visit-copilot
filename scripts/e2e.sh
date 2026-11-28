#!/bin/bash
# Full end-to-end run on this checkout with the real Gemini key from .env.
#   bash scripts/e2e.sh                  backend e2e over HTTP (demo path steps 1-3)
#   E2E_GATE=1 bash scripts/e2e.sh       also ruff + pytest first
#   E2E_AB=1 bash scripts/e2e.sh         also the native vs ai_layer A/B afterwards
#   FACT_SOURCE=native bash scripts/e2e.sh   run the e2e on the old fact source
set -u
cd "$(dirname "$0")/.." || exit 1
PORT="${E2E_PORT:-8011}"
BASE="http://127.0.0.1:$PORT"

[ -f .env ] || { echo "no .env in $(pwd)"; exit 1; }
grep -q '^GEMINI_API_KEY=..' .env || { echo "GEMINI_API_KEY is empty in .env"; exit 1; }
echo "branch $(git branch --show-current 2>/dev/null || echo '?') commit $(git log -1 --format=%h 2>/dev/null || echo '?')"
echo "fact source ${FACT_SOURCE:-ai_layer}"

if [ "${E2E_GATE:-0}" = 1 ]; then
  echo "== gate"
  uv run ruff check . >/dev/null 2>&1 && echo "  ruff ok" || echo "  ruff FAILED (uv run ruff check .)"
  uv run pytest -q 2>&1 | tail -1 | sed 's/^/  pytest: /'
  echo "  (2 failures in tests/test_reonic_ground_truth.py are known and also on main)"
fi

echo "== starting backend on $BASE"
LOG="$(mktemp -t e2e_backend.XXXXXX)"
FACT_SOURCE="${FACT_SOURCE:-ai_layer}" CLICKHOUSE_MODE="${CLICKHOUSE_MODE:-fallback}" MOCK_GEMINI=0 \
  uv run --env-file .env uvicorn app.main:app --host 127.0.0.1 --port "$PORT" >"$LOG" 2>&1 &
SERVER=$!
trap 'kill $SERVER 2>/dev/null; wait $SERVER 2>/dev/null' EXIT
for _ in $(seq 1 60); do
  curl -sf "$BASE/api/health" >/dev/null 2>&1 && break
  kill -0 $SERVER 2>/dev/null || { echo "backend died, log: $LOG"; tail -20 "$LOG"; exit 1; }
  sleep 1
done

echo "== e2e"
uv run --env-file .env python scripts/e2e_check.py --base "$BASE" --visit eval/visits/demo-lindenweg
RC=$?
echo "backend log: $LOG (warnings about skipped steps show up there)"

if [ "${E2E_AB:-0}" = 1 ]; then
  echo "== A/B native vs ai_layer (real Gemini, a few minutes)"
  CLICKHOUSE_MODE=fallback MOCK_GEMINI=0 uv run --env-file .env python -m eval.ab_fact_source --out /tmp/ab_result.json
fi
exit $RC
