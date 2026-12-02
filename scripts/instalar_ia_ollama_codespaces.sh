#!/usr/bin/env bash
# Install Ollama from its official Linux installer, pull a small model and
# configure the BI Factory API. Run only inside the intended Codespaces.
# Never changes Git branches, source data, PDFs, products or editor processes.
set -Eeuo pipefail

ROOT=/workspaces/bi-factory-seppe
MODEL=qwen3:1.7b
OLLAMA_URL=http://127.0.0.1:11434
LOG_DIR=/tmp/bi-factory-seppe-logs
CONF="$ROOT/.git/bi-factory-ollama.env"
STARTER="$ROOT/scripts/start_bi_factory_codespaces.sh"
STAMP="$(date +%Y%m%d-%H%M%S)"
BACKUP="$ROOT/.git/backups/ollama-$STAMP"
mkdir -p "$LOG_DIR"

info(){ printf 'INFO: %s\n' "$*"; }
fail(){ printf 'ERRO: %s\n' "$*" >&2; exit 1; }
http_ok(){ curl --silent --fail --max-time 3 "$1" >/dev/null 2>&1; }

[[ -d "$ROOT/.git" ]] || fail "Este não é o Codespaces do bi-factory-seppe."
cd "$ROOT"
for cmd in curl python3 git setsid; do
 command -v "$cmd" >/dev/null 2>&1 || fail "Comando necessário indisponível: $cmd"
done

# Check the predictable insertion point before any download or installation.
[[ -f "$STARTER" && ! -L "$STARTER" ]] || fail "Inicializador da API não encontrado com segurança."
python3 - "$STARTER" <<'PY'
from pathlib import Path
import sys
s=Path(sys.argv[1]).read_text()
anchor='if ! is_listening 8505; then'
marker='# BI_FACTORY_OLLAMA_AUTOSTART_V1'
if marker not in s and s.count(anchor)!=1:
    raise SystemExit("ERRO: Ponto de inicialização não identificado; nenhum componente foi instalado.")
if marker in s and s.count(marker)!=1:
    raise SystemExit("ERRO: Configuração Ollama anterior desconhecida; preservada.")
print("OK: ponto de integração do inicializador identificado.")
PY

# GitHub Codespaces can have 8 GB RAM and 32 GB disk. Do not assume actual quota.
MEM_BYTES="$(python3 - <<'PY'
from pathlib import Path
p=Path("/sys/fs/cgroup/memory.max")
try:
    raw=p.read_text().strip()
    if raw != "max": print(int(raw)); raise SystemExit
except (OSError,ValueError): pass
mem=Path("/proc/meminfo").read_text()
print(int(next(l.split()[1] for l in mem.splitlines() if l.startswith("MemTotal:")))*1024)
PY
)"
DISK_BYTES="$(python3 - <<'PY'
import shutil
print(shutil.disk_usage("/workspaces/bi-factory-seppe").free)
PY
)"
info "RAM estimada: $((MEM_BYTES/1024/1024)) MiB; espaço livre: $((DISK_BYTES/1024/1024)) MiB"
((MEM_BYTES >= 5*1024*1024*1024)) || fail "RAM insuficiente (<5 GiB). Amplie o Codespaces antes da IA local."
if ! command -v ollama >/dev/null 2>&1; then
  ((DISK_BYTES >= 7*1024*1024*1024)) || fail "Espaço insuficiente para instalar Ollama e baixar o modelo (<7 GiB)."
  # Ollama precisa de zstd para descompactar o pacote oficial no Linux.
  if ! command -v zstd >/dev/null 2>&1; then
    command -v apt-get >/dev/null 2>&1 || fail "zstd ausente e apt-get indisponível; instale zstd pelo gerenciador do sistema."
    APT_RUN=(env DEBIAN_FRONTEND=noninteractive)
    if (( EUID != 0 )); then
      command -v sudo >/dev/null 2>&1 || fail "zstd ausente; sudo indisponível neste Codespaces."
      sudo -n true >/dev/null 2>&1 || fail "zstd ausente; sudo sem senha não autorizado. Instale zstd manualmente."
      APT_RUN=(sudo -n env DEBIAN_FRONTEND=noninteractive)
    fi
    info "Dependência zstd ausente. Instalando automaticamente via apt-get (Debian/Ubuntu)."
    # Repositório Yarn pode ter chave expirada/ausente no Codespaces. Não
    # modificar /etc/apt, aceitar pacotes sem assinatura ou apagar repositórios.
    install_zstd_without_broken_yarn() (
      set -Eeuo pipefail
      local isolated_sources
      isolated_sources="$(mktemp -d -t seppe-apt-sources-XXXXXX)"
      trap 'rm -rf -- "$isolated_sources"' EXIT
      chmod 755 "$isolated_sources"
      python3 - "$isolated_sources" <<'PYAPT'
from pathlib import Path
import re
import sys

destination = Path(sys.argv[1])
root = Path("/etc/apt")
directory = root / "sources.list.d"
paths = [root / "sources.list"]
if directory.is_dir():
    paths.extend(sorted(directory.iterdir()))
ignored = 0
enabled = 0
for source in paths:
    if not source.is_file() or source.suffix not in (".list", ".sources"):
        continue
    original = source.read_text(encoding="utf-8", errors="replace")
    if source.suffix == ".list":
        lines = []
        for line in original.splitlines(keepends=True):
            active = line.lstrip()
            if (active.startswith(("deb ", "deb-src ")) and
                    "dl.yarnpkg.com/debian" in active.lower()):
                ignored += 1
                continue
            lines.append(line)
        remaining = "".join(lines)
        active_source = any(line.lstrip().startswith(("deb ", "deb-src "))
                            for line in lines)
    else:
        blocks = re.split(r"\n\s*\n", original)
        kept = []
        for block in blocks:
            if ("dl.yarnpkg.com/debian" in block.lower() and
                    re.search(r"(?im)^\s*URIs:\s*", block)):
                ignored += 1
                continue
            kept.append(block)
        remaining = "\n\n".join(kept) + "\n"
        active_source = any(re.search(r"(?im)^\s*Types:\s*deb\b", block)
                            for block in kept)
    if not remaining.strip():
        continue
    output_name = "00-seppe-main.list" if source == root / "sources.list" else source.name
    (destination / output_name).write_text(remaining, encoding="utf-8")
    enabled += int(active_source)
if not ignored or not enabled:
    raise SystemExit("Fontes APT confiáveis não identificadas após isolar Yarn; nada foi instalado.")
print("OK: origem Yarn com problema isolada apenas nesta instalação; fontes originais preservadas.")
PYAPT
      # APT verifica normalmente as assinaturas dos repositórios restantes.
      local -a options=(
        -o "Dir::Etc::sourcelist=/dev/null"
        -o "Dir::Etc::sourceparts=$isolated_sources"
      )
      "${APT_RUN[@]}" apt-get "${options[@]}" update -qq &&
      "${APT_RUN[@]}" apt-get "${options[@]}" install -y --no-install-recommends zstd
    )
    if "${APT_RUN[@]}" apt-get update -qq; then
      "${APT_RUN[@]}" apt-get install -y --no-install-recommends zstd ||
        fail "Falha ao instalar zstd pelos repositórios verificados."
    else
      info "APT geral bloqueado. Tentando instalar zstd com fontes temporárias, excluindo somente Yarn."
      install_zstd_without_broken_yarn ||
        fail "Instalação zstd bloqueada mesmo com Yarn isolado; fontes e assinaturas originais preservadas."
    fi
    command -v zstd >/dev/null 2>&1 || fail "Pacote zstd solicitado, mas comando indisponível."
    info "Dependência zstd instalada e validada."
  else
    info "Dependência zstd já está disponível."
  fi
  info "Ollama não instalado; instalação oficial de https://ollama.com/install.sh"
  TEMP="$(mktemp -d -t seppe-ollama-XXXXXX)"
  trap 'rm -rf "$TEMP"' EXIT
  curl -fL --proto '=https' --tlsv1.2 --retry 2 --connect-timeout 15 \
    https://ollama.com/install.sh -o "$TEMP/install.sh"
  # Official installer may use sudo and install system components.
  sh "$TEMP/install.sh" || fail "Instalação oficial do Ollama falhou; API e PDFs preservados."
  command -v ollama >/dev/null 2>&1 || fail "Instalador terminou sem disponibilizar ollama no PATH."
else
  info "Ollama já está instalado: $(command -v ollama)"
fi

if ! http_ok "$OLLAMA_URL/api/tags"; then
  info "Iniciando servidor Ollama, somente em 127.0.0.1:11434."
  setsid -f env OLLAMA_HOST=127.0.0.1:11434 \
      OLLAMA_MAX_LOADED_MODELS=1 OLLAMA_NUM_PARALLEL=1 \
      OLLAMA_CONTEXT_LENGTH=4096 OLLAMA_KEEP_ALIVE=2m \
      ollama serve >"$LOG_DIR/ollama-11434.log" 2>&1 < /dev/null
  for _ in $(seq 1 50); do
    http_ok "$OLLAMA_URL/api/tags" && break
    sleep 1
  done
fi
http_ok "$OLLAMA_URL/api/tags" || fail "Servidor Ollama indisponível: $LOG_DIR/ollama-11434.log"

if ! ollama list | grep -Eq '^qwen3:1\.7b([[:space:]]|$)'; then
  ((DISK_BYTES >= 2*1024*1024*1024)) || fail "Espaço insuficiente para baixar modelo."
  info "Baixando modelo $MODEL da biblioteca oficial (aproximadamente 1,4 GB)."
  ollama pull "$MODEL" || fail "Falha no download de $MODEL; reinicie este instalador para tentar novamente."
else
  info "Modelo $MODEL já está disponível."
fi

info "Testando geração real do modelo."
python3 - "$OLLAMA_URL" "$MODEL" <<'PY'
import json,sys,urllib.request
base,model=sys.argv[1:]
body=json.dumps({"model":model,"stream":False,"format":"json","think":False,
                 "options":{"num_predict":120,"num_ctx":2048,"temperature":0},
                 "prompt":"Responda somente em JSON com status=OK e teste=funcionando."}).encode()
request=urllib.request.Request(base+"/api/generate",data=body,
                               headers={"Content-Type":"application/json"})
try:
    with urllib.request.urlopen(request,timeout=120) as resp:
        outer=json.load(resp)
    inner=json.loads(outer.get("response",""))
    assert str(inner.get("status","")).upper()=="OK", "status não é OK"
    print("OK: geração real do Ollama validada.")
except Exception as exc:
    raise SystemExit("ERRO: modelo disponível, mas geração JSON falhou: "+str(exc)[:160])
PY

# Local compatibility patch: extended CPU timeout and disable optional thinking.
# Does not overwrite any other library customization.
LIBRARY="$ROOT/scripts/bi_knowledge_library.py"
if [[ -f "$LIBRARY" && ! -L "$LIBRARY" ]]; then
  mkdir -p "$BACKUP"
  cp -p "$LIBRARY" "$BACKUP/bi_knowledge_library.py"
  python3 - "$LIBRARY" <<'PY'
from pathlib import Path
import os,sys,tempfile
p=Path(sys.argv[1]); data=p.read_text()
legacy='"model":model,"stream":False,"format":"json",\n        "options":{"temperature":0.1,"num_predict":450}'
updated='"model":model,"stream":False,"format":"json","think":False,\n        "options":{"temperature":0.1,"num_predict":350,"num_ctx":4096}'
edits=[]
if legacy in data:
    data=data.replace(legacy,updated,1)
    edits.append("JSON/Ollama CPU")
old_timeout="with urlopen(request,timeout=20) as response:"
if old_timeout in data:
    data=data.replace(old_timeout,"with urlopen(request,timeout=100) as response:",1)
    edits.append("tempo de resposta CPU")
if not edits:
    print("INFO: integração do Ollama na biblioteca mantida sem alterações.")
else:
    compile(data,str(p),"exec")
    fd,tmp=tempfile.mkstemp(prefix=".ollama-lib-",dir=p.parent)
    with os.fdopen(fd,"w") as output:
        output.write(data);output.flush();os.fsync(output.fileno())
    os.chmod(tmp,p.stat().st_mode & 0o777)
    os.replace(tmp,p)
    print("OK: biblioteca atualizada de forma pontual: "+", ".join(edits))
PY
fi

# Persist configuration in .git (not committed) and patch only the starter.
mkdir -p "$BACKUP"
[[ ! -f "$CONF" ]] || cp -p "$CONF" "$BACKUP/bi-factory-ollama.env"
cp -p "$STARTER" "$BACKUP/start_bi_factory_codespaces.sh"
printf 'export BI_KNOWLEDGE_OLLAMA_MODEL=%s\nexport BI_KNOWLEDGE_OLLAMA_URL=%s\n' \
    "$MODEL" "$OLLAMA_URL" > "$CONF"
chmod 600 "$CONF"
python3 - "$STARTER" <<'PY'
from pathlib import Path
import os,sys,tempfile
f=Path(sys.argv[1])
s=f.read_text()
marker="# BI_FACTORY_OLLAMA_AUTOSTART_V1"
anchor="if ! is_listening 8505; then"
if marker in s:
    print("OK: inicialização automática de Ollama já configurada.")
    raise SystemExit(0)
if s.count(anchor)!=1:
    raise SystemExit("ERRO: inicializador personalizado; alterações preservadas.")
patch='''# BI_FACTORY_OLLAMA_AUTOSTART_V1
if [[ -f "$ROOT/.git/bi-factory-ollama.env" ]]; then
  source "$ROOT/.git/bi-factory-ollama.env"
  if command -v ollama >/dev/null 2>&1; then
    if ! curl -fsS --max-time 3 http://127.0.0.1:11434/api/tags >/dev/null 2>&1; then
      setsid -f env OLLAMA_HOST=127.0.0.1:11434 OLLAMA_MAX_LOADED_MODELS=1 \\
         OLLAMA_NUM_PARALLEL=1 OLLAMA_CONTEXT_LENGTH=4096 OLLAMA_KEEP_ALIVE=2m \\
         ollama serve > "$LOG_DIR/ollama-11434.log" 2>&1 < /dev/null
    fi
  fi
fi
'''
updated=s.replace(anchor,patch+anchor,1)
fd,temp=tempfile.mkstemp(prefix=".ollama-starter-",dir=f.parent)
with os.fdopen(fd,"w") as output:
    output.write(updated)
    output.flush(); os.fsync(output.fileno())
os.chmod(temp,f.stat().st_mode & 0o777)
os.replace(temp,f)
print("OK: autostart do Ollama configurado sem reescrever rotas do BI Factory.")
PY
bash -n "$STARTER" || fail "Falha de sintaxe no inicializador; restaure o backup $BACKUP/start_bi_factory_codespaces.sh"
info "Backup do inicializador em $BACKUP"

# Restart only a verified BI Factory API process from this very workspace.
python3 - "$ROOT" <<'PY'
import os,signal,sys,time
from pathlib import Path
root=Path(sys.argv[1])
pids=[]
for p in Path("/proc").iterdir():
    if not p.name.isdigit():continue
    try:
        cmd=(p/"cmdline").read_bytes().replace(b"\0",b" ").decode()
        if "scripts/serve_bi_factory_api.py" in cmd and (p/"cwd").resolve()==root:
            pids.append(int(p.name))
    except (OSError,PermissionError,ValueError):
        pass
if len(pids)==1:
    print("INFO: reiniciando apenas a API 8505 identificada (PID %d)." % pids[0])
    os.kill(pids[0],signal.SIGTERM)
    for _ in range(60):
        try:os.kill(pids[0],0)
        except ProcessLookupError:break
        time.sleep(.2)
elif not pids:
    print("INFO: API 8505 não estava rodando; o inicializador irá iniciar.")
else:
    raise SystemExit("ERRO: múltiplos processos de API; reinício cancelado para preservá-los.")
PY
bash "$STARTER" || fail "Ollama/modelo instalados, mas inicialização da API falhou. Confira $LOG_DIR"
info "Verificando conexão com a API 8505."
python3 - "$ROOT" "$MODEL" <<'PY'
import json,sys
from pathlib import Path
from urllib.request import urlopen
root,model=Path(sys.argv[1]),sys.argv[2]
with urlopen("http://127.0.0.1:8505/api/projects/pmcg-financas-publicas/knowledge-memory",timeout=8) as reply:
    status=json.load(reply)
print("PDFs já indexados:",status.get("indexed_documents","indisponível"))
matched=[]
for p in Path("/proc").iterdir():
    if not p.name.isdigit():continue
    try:
        cmd=(p/"cmdline").read_bytes().replace(b"\0",b" ").decode()
        if "scripts/serve_bi_factory_api.py" not in cmd or (p/"cwd").resolve()!=root:continue
        env=(p/"environ").read_bytes()
        matched.append(b"BI_KNOWLEDGE_OLLAMA_MODEL="+model.encode()+b"\0" in b"\0"+env)
    except (OSError,ValueError,PermissionError):
        continue
if len(matched)!=1 or not matched[0]:
    raise SystemExit("AVISO: API respondeu, mas o processo não confirmou o modelo. Execute o diagnóstico.")
print("OK: API 8505 está rodando com BI_KNOWLEDGE_OLLAMA_MODEL="+model)
PY
echo 'OK: Ollama e modelo conectados à API. Confira a interpretação dos PDFs na tela Conhecimento.'
echo 'Observação: processamento pode ser lento em Codespaces sem GPU; leia/valide as respostas antes da aprovação.'
