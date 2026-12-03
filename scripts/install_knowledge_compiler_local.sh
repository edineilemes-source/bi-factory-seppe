#!/usr/bin/env bash
# Instalação explicitamente iniciada pelo operador. Nenhuma ação da ponte.
set -Eeuo pipefail
umask 077
ROOT=/workspaces/bi-factory-seppe
SHA=28a5260287c27d934ea1057dba622c3e8a13bc26
PROJECT=pmcg-financas-publicas
MODEL=qwen3:1.7b
PHASE=preflight
trap 'printf "BLOCKED | ETAPA=%s | LINHA=%s\n" "$PHASE" "$LINENO" >&2' ERR
cd "$ROOT"
test "$(git rev-parse --show-toplevel)" = "$ROOT"
test "$(git branch --show-current)" = "teste/cadastro-filtros-20261113"
git cat-file -e "$SHA^{commit}"
BASE="$ROOT/.git/knowledge-compiler-v1"
test ! -L "$BASE"
mkdir -p "$BASE"
exec 9>"$BASE/install.lock"
flock -n 9 || { echo "BLOCKED: INSTALACAO_EM_ANDAMENTO"; exit 1; }
echo "COMPILADOR_INSTALADOR_V1 | SEM ALTERAR CHECKOUT OU SERVICOS"
PHASE=preflight_espaco
FREE=$(df -Pk "$BASE" | awk 'NR==2 {print $4}')
if [[ "$FREE" -lt 8388608 ]]; then
  echo "BLOCKED: ESPACO_LIVRE_INFERIOR_A_8_GIB"; exit 1
fi
PHASE=ambiente
python3 -m venv "$BASE/venv"
PY="$BASE/venv/bin/python"
export PIP_DISABLE_PIP_VERSION_CHECK=1
export PIP_NO_CACHE_DIR=1
PHASE=dependencias_llamaindex
"$PY" -m pip install --index-url https://pypi.org/simple llama-index-core llama-index-llms-ollama 'pydantic>=2,<3'
PHASE=dependencias_docling
# CPU, evita baixar CUDA desnecessariamente no Codespaces.
"$PY" -m pip install --index-url https://download.pytorch.org/whl/cpu torch torchvision
"$PY" -m pip install --index-url https://pypi.org/simple docling
PHASE=pesos_docling
mkdir -p "$BASE/models"
"$BASE/venv/bin/docling-tools" models download --output-dir "$BASE/models"
PHASE=validacao_dependencias
"$PY" -m pip check
"$PY" -m pip freeze > "$BASE/requirements.installed.txt"
PHASE=codigo_versionado
for name in bi_knowledge_compiler.py test_bi_knowledge_compiler.py; do
  git show "$SHA:scripts/$name" > "$BASE/$name.tmp"
  "$PY" -m py_compile "$BASE/$name.tmp"
  mv "$BASE/$name.tmp" "$BASE/$name"
done
export PYTHONPATH="$ROOT/scripts"
export HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1
export DOCLING_SECURITY_REFUSE_UNPINNED_REMOTE_CODE=1
export ANONYMIZED_TELEMETRY=False
export NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost
PHASE=testes_offline
"$PY" "$BASE/test_bi_knowledge_compiler.py" -v
"$PY" -c 'from llama_index.llms.ollama import Ollama; from docling.document_converter import DocumentConverter; print("DEPENDENCIAS_IMPORTADAS=OK")'
echo "COMPILADOR_DEPENDENCIAS_INSTALADAS"
PHASE=validacao_ollama_pdf
# Só utiliza documentos ativos do projeto e modelo já instalado.
# Não imprime conteúdo documental, nem executa SQL gerado.
"$PY" - "$BASE" "$PROJECT" "$MODEL" <<'PYCODE'
import sys,time,json
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from bi_knowledge_compiler import project_sources, local_extractor, open_store, compile_chunk, chunks, catalog
pid,model=sys.argv[2:]
root,docs,index=project_sources(pid)
if not docs:
    raise SystemExit("BLOCKED: SEM_PDFS_ATIVOS")
extract=local_extractor(model,2048)
db=open_store(root/"knowledge_compiler_v1.sqlite3")
summary=[]
for doc in docs[:2]:
    entry=index.get(doc["id"],{})
    if entry.get("sha256")!=doc["sha256"]:
        summary.append({"status":"indice_desatualizado"})
        continue
    pages=entry.get("pages",[])
    if not pages:
        summary.append({"status":"sem_texto"})
        continue
    page=next((p for p in pages if "capacidade de pagamento" in p["text"].lower()),pages[0])
    offset, passage=next(chunks(page["text"]))
    start=time.monotonic()
    try:
        status=compile_chunk(db,doc,page["page"],offset,passage,model,extract)
        count=sum(x["evidence"]["document_id"]==doc["id"] for x in catalog(db,{doc["id"]:doc["sha256"]}))
        summary.append({"status":status,"pagina":page["page"],"candidatos_documento":count,"segundos":round(time.monotonic()-start,1)})
    except Exception as exc:
        summary.append({"status":"falha","categoria":type(exc).__name__,"segundos":round(time.monotonic()-start,1)})
    print(json.dumps(summary[-1],ensure_ascii=False),flush=True)
db.close()
if not summary or any(x["status"] not in ("compiled","skipped") or not x.get("candidatos_documento") for x in summary):
    raise SystemExit("BLOCKED: EXTRACAO_REAL_NAO_VALIDADA")
print("COMPILADOR_PILOTO_INDICE_REAL_OK | REQUER_REVISAO_SEMANTICA | DOCLING_CONVERSAO_REAL_PENDENTE")
PYCODE
echo "CHECKOUT E PORTAS PRESERVADOS | INTERFACE 8506 AINDA NAO INTEGRADA"
