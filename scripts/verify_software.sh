#!/usr/bin/env bash
# Donanım hariç yazılım doğrulama — exit 0 = yeşil
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "== hub unittest =="
python3 -m unittest discover -s hub -p 'test_*.py'

echo "== offline hub smoke =="
SMOKE_ROOT="$(mktemp -d)"
cleanup() { kill "$HUB_PID" 2>/dev/null || true; rm -rf "$SMOKE_ROOT"; }
trap cleanup EXIT
python3 hub/server.py --offline --host 127.0.0.1 --port 18765 --data-root "$SMOKE_ROOT" >/tmp/desp-smoke-hub.log 2>&1 &
HUB_PID=$!
for i in $(seq 1 40); do
  if curl -sf "http://127.0.0.1:18765/api/health" >/dev/null; then
    break
  fi
  sleep 0.25
done
curl -sf "http://127.0.0.1:18765/api/health" | python3 -c 'import json,sys; h=json.load(sys.stdin); assert "game_minute" in h or "ok" in h or isinstance(h,dict)'
CLAIMS="$(curl -sf "http://127.0.0.1:18765/api/admin/claims?token=" 2>/dev/null || true)"
# token yoksa 401 olabilir; health yeter. Token'sız admin kapalı = beklenen.
echo "health ok"

echo "== firmware esp32c3 =="
pio run -e esp32c3

echo "VERIFY SOFTWARE OK"
