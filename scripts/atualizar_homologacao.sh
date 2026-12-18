#!/usr/bin/env bash
# Atualiza e (re)inicia a homologação do BI Factory num único comando.
# Uso: bash scripts/atualizar_homologacao.sh [branch] [porta_api] [porta_ui]
# Padrão: feature/cubo-generico-editor, API 8508, UI 8511.
# Preserva storage/ e dados locais; alterações locais não salvas vão para um git stash.
set -euo pipefail
BRANCH="${1:-feature/cubo-generico-editor}"
API_PORT="${2:-8508}"
UI_PORT="${3:-8511}"
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
LOG="/tmp/bi-factory-${UI_PORT}.log"
cd "$ROOT"

for p in "$API_PORT" "$UI_PORT"; do
  if (( p >= 8512 && p <= 8516 )); then echo "Porta $p é reservada a outro projeto."; exit 1; fi
done

echo "==> 1/5 Código ($BRANCH)"
if [[ -n "$(git status --porcelain)" ]]; then
  git stash push -u -m "auto antes de atualizar homologacao $(date +%F_%H%M)" >/dev/null
  echo "    alterações locais guardadas em: git stash list"
fi
git fetch -q origin "$BRANCH"
git checkout -q --detach FETCH_HEAD
echo "    versão: $(git log --oneline -1)"

echo "==> 2/5 Python"
[[ -x .venv/bin/python ]] || python3 -m venv .venv
.venv/bin/python -m pip install -q --disable-pip-version-check -r requirements.txt

echo "==> 3/5 Interface (npm ci)"
npm ci --prefix web/bi_factory --no-audit --no-fund --loglevel=error

echo "==> 4/5 Parando o que estiver nas portas $API_PORT e $UI_PORT"
port_pids(){
  if command -v ss >/dev/null; then ss -ltnpH "sport = :$1" 2>/dev/null | grep -o 'pid=[0-9]*' | cut -d= -f2
  elif command -v lsof >/dev/null; then lsof -t -iTCP:"$1" -sTCP:LISTEN 2>/dev/null
  elif command -v fuser >/dev/null; then fuser "$1"/tcp 2>/dev/null | tr ' ' '\n'
  fi | sort -u | grep -E '^[0-9]+$' || true
}
port_busy(){ "$ROOT/.venv/bin/python" -c "import socket,sys;s=socket.socket();s.settimeout(1);sys.exit(0 if s.connect_ex(('127.0.0.1',$1))==0 else 1)"; }
for p in "$API_PORT" "$UI_PORT"; do
  for pid in $(port_pids "$p"); do kill "$pid" 2>/dev/null || true; done
done
for i in $(seq 1 30); do
  busy=0
  for p in "$API_PORT" "$UI_PORT"; do port_busy "$p" && busy=1; done
  (( busy == 0 )) && break
  sleep 0.5
done
for p in "$API_PORT" "$UI_PORT"; do port_busy "$p" && { echo "Porta $p continua ocupada por outro processo."; exit 1; }; done

echo "==> 5/5 Iniciando (log: $LOG)"
BI_FACTORY_PYTHON="$ROOT/.venv/bin/python" BI_FACTORY_API_PORT="$API_PORT" BI_FACTORY_UI_PORT="$UI_PORT" \
  nohup bash scripts/start_bi_factory.sh >"$LOG" 2>&1 &
for i in $(seq 1 90); do
  if curl -fsS --max-time 2 "http://127.0.0.1:$UI_PORT/" >/dev/null 2>&1 \
     && curl -fsS --max-time 2 "http://127.0.0.1:$API_PORT/api/overview" >/dev/null 2>&1; then
    url="http://127.0.0.1:$UI_PORT/"
    if [[ -n "${CODESPACE_NAME:-}" ]]; then
      url="https://${CODESPACE_NAME}-${UI_PORT}.${GITHUB_CODESPACES_PORT_FORWARDING_DOMAIN:-app.github.dev}/"
    fi
    echo ""
    echo "PRONTO — $(git log --oneline -1)"
    echo "Abra: $url"
    exit 0
  fi
  sleep 1
done
echo "Não subiu em 90 s. Últimas linhas do log:"; tail -30 "$LOG"; exit 1
