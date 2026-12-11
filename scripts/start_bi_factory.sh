#!/usr/bin/env bash
# Canonical launcher; run from any checkout, not a fixed Codespaces path.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
API_PORT="${BI_FACTORY_API_PORT:-8505}"
UI_PORT="${BI_FACTORY_UI_PORT:-8506}"
PYTHON="${BI_FACTORY_PYTHON:-python3}"
export BI_FACTORY_API_PORT="$API_PORT"
export BI_FACTORY_UI_PORT="$UI_PORT"
export BI_KNOWLEDGE_OLLAMA_MODEL="${BI_KNOWLEDGE_OLLAMA_MODEL:-qwen3:4b}"
cd "$ROOT"
test -x web/bi_factory/node_modules/.bin/vite || { echo "Execute npm ci --prefix web/bi_factory"; exit 1; }
"$PYTHON" - "$API_PORT" "$UI_PORT" <<'PY'
import socket,sys
ports=[int(x) for x in sys.argv[1:]]
assert len(set(ports))==2 and all(1024<=p<=65535 for p in ports)
for port in ports:
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1",port))==0:raise SystemExit("Porta ocupada: "+str(port))
PY
"$PYTHON" -u scripts/serve_bi_factory_api.py --port "$API_PORT" &
API_PID=$!
UI_PID=
cleanup(){
  if [[ -n "$UI_PID" ]]; then kill "$UI_PID" 2>/dev/null || true; fi
  kill "$API_PID" 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 130' INT TERM
for i in $(seq 1 40); do
  kill -0 "$API_PID" 2>/dev/null || exit 1
  if curl -fsS --max-time 2 "http://127.0.0.1:$API_PORT/api/overview" >/dev/null; then break; fi
  sleep 1
done
curl -fsS --max-time 2 "http://127.0.0.1:$API_PORT/api/overview" >/dev/null
cd "$ROOT/web/bi_factory"
./node_modules/.bin/vite --host "${BI_FACTORY_UI_HOST:-0.0.0.0}" --port "$UI_PORT" --strictPort &
UI_PID=$!
echo "BI Factory | API $API_PORT | UI $UI_PORT"
wait -n "$API_PID" "$UI_PID"
