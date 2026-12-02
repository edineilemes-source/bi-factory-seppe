#!/usr/bin/env python3
"""Instalador limitado: reduzir contexto de RAG somente se teste real funcionar.

Uso via git show da branch verificada:
git show REF:scripts/bi_factory_ollama_rag_repair.py | python3 -u -

Não faz merge/checkout, não altera PDFs, índices, produtos, layouts, ECharts,
React, modelos nem armazenamento. Só ajusta três parâmetros, no corpo da
função interpret_for_model, do arquivo de biblioteca Python do Codespaces.
Testa os mesmos PDFs/modelo em memória antes de gravar, e faz backup e rollback.
"""
from __future__ import annotations

import ast
from datetime import datetime,timezone
import hashlib
import importlib
import json
import os
from pathlib import Path
import re
import signal
import stat
import subprocess
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import urlopen

ROOT=Path("/workspaces/bi-factory-seppe")
LIB=ROOT/"scripts/bi_knowledge_library.py"
BACKUP_ROOT=ROOT/".git/bi-factory-bridge-v2/backups"
STARTER=ROOT/"scripts/start_bi_factory_codespaces.sh"
PROJECT="pmcg-financas-publicas"
MARKER="# BI_FACTORY_OLLAMA_RAG_CTX_ADAPT_V1"
# 2 trechos primeiro, depois 1. Mesmo com contexto menor, nenhuma lei,
# fórmula ou regra pode ser inventada; biblioteca mantém seu prompt de cautela.
PROFILES=(
    ("REDUZIDO_2",2,320,1024,220),
    ("MINIMO_1",1,250,1024,180),
)
MAX_LIB_SIZE=300_000


def sha(data):
    return hashlib.sha256(data).hexdigest()


def get_api_processes():
    result=[]
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            cmd=(p/"cmdline").read_bytes().replace(b"\0",b" ").decode("utf-8","replace")
            if "scripts/serve_bi_factory_api.py" not in cmd:
                continue
            if (p/"cwd").resolve()!=ROOT:
                continue
            result.append(int(p.name))
        except (OSError,ValueError):
            continue
    return result


def api_env(pid):
    raw=(Path("/proc")/str(pid)/"environ").read_bytes()
    values={}
    for name in (b"BI_KNOWLEDGE_OLLAMA_MODEL",b"BI_KNOWLEDGE_OLLAMA_URL"):
        found=[item[len(name)+1:].decode("utf-8","replace")
               for item in raw.split(b"\0") if item.startswith(name+b"=")]
        if len(found)>1:
            raise RuntimeError("VARIAVEL_MODELO_DUPLICADA")
        values[name.decode()]=found[0] if found else ""
    return values


def http_ok(port,path):
    try:
        with urlopen(f"http://127.0.0.1:{port}{path}",timeout=6) as response:
            return response.status==200
    except (OSError,HTTPError,URLError):
        return False


def checked_library():
    if not (ROOT/".git").is_dir():
        raise RuntimeError("CHECKOUT_DESCONHECIDO")
    if not LIB.is_file() or LIB.is_symlink() or not LIB.resolve().is_relative_to(ROOT.resolve()):
        raise RuntimeError("BIBLIOTECA_LOCAL_INSEGURA")
    if LIB.stat().st_size>MAX_LIB_SIZE:
        raise RuntimeError("BIBLIOTECA_LOCAL_MUITO_GRANDE")
    return LIB.read_bytes(),stat.S_IMODE(LIB.stat().st_mode)


def segment_range(source):
    tree=ast.parse(source,filename=str(LIB))
    functions=[node for node in tree.body
               if isinstance(node,ast.FunctionDef) and node.name=="interpret_for_model"]
    if len(functions)!=1:
        raise RuntimeError("INTERPRETADOR_LOCAL_AUSENTE_OU_AMBIGUO")
    func=functions[0]
    lines=source.splitlines(keepends=True)
    start=sum(len(line) for line in lines[:func.lineno-1])
    end=sum(len(line) for line in lines[:func.end_lineno])
    return start,end


def patch_profile(source,profile):
    name,count,length,context,predict=profile
    if MARKER in source:
        raise RuntimeError("PERFIL_ADAPTATIVO_JA_INSTALADO")
    start,end=segment_range(source)
    original=source[start:end]
    # Ênfase em substituição estritamente limitada, com bloqueio no caso de
    # qualquer alteração personalizada das âncoras esperadas da função.
    replacements=(
        ('for i,item in enumerate(evidence["matches"],1):',
         'for i,item in enumerate(evidence["matches"][:'+str(count)+'],1):'),
        ('+item["excerpt"][:800])',
         '+item["excerpt"][:'+str(length)+'])'),
        ('"num_predict":350,"num_ctx":4096',
         '"num_predict":'+str(predict)+',"num_ctx":'+str(context)),
    )
    modified=original
    for before,after in replacements:
        if modified.count(before)!=1:
            raise RuntimeError("ANCORA_RAG_LOCAL_NAO_RECONHECIDA_"+name)
        modified=modified.replace(before,after,1)
    if modified.count('    snippets=[]')!=1:
        raise RuntimeError("ANCORA_SNIPPETS_LOCAL_NAO_RECONHECIDA")
    modified=modified.replace('    snippets=[]','    '+MARKER+'\n    snippets=[]',1)
    full=source[:start]+modified+source[end:]
    compile(full,str(LIB),"exec")
    if full[:start]!=source[:start] or full[start+len(modified):]!=source[end:]:
        raise RuntimeError("PATCH_FORA_DA_FUNCAO")
    return full


def candidate_result(library,source):
    """Executa apenas a função ajustada em namespace isolado sem gravação.

    Reaproveita a biblioteca já importada (incluindo pesquisa documental
    existente), mas não substitui a função ativa do processo da API.
    """
    start,end=segment_range(source)
    candidate_function=source[start:end]
    tree=ast.parse(candidate_function,filename=str(LIB))
    if len(tree.body)!=1 or not isinstance(tree.body[0],ast.FunctionDef):
        raise RuntimeError("CANDIDATO_FUNCAO_INVALIDA")
    namespace=dict(vars(library))
    exec(compile(tree,str(LIB),"exec"),namespace)
    candidate=namespace["interpret_for_model"]
    outcome=candidate({"project_id":PROJECT,"question":"capag"})
    interp=outcome.get("interpretation") or {}
    explanation=interp.get("explicacao")
    refs=interp.get("referencias")
    cited=bool(isinstance(refs,list) and refs)
    # Não aceitar a flag ai_enabled sem texto e referências válidas.
    success=(outcome.get("ai_enabled") is True
             and isinstance(explanation,str) and len(explanation.strip())>=25
             and cited and len(outcome.get("evidence",[]))>=1)
    # O erro (se houver) não é exposto: pode incluir dados internos do backend.
    return bool(success)


def atomic_write(path,contents,mode):
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".knowledge-rag-",delete=False) as tmp:
        temp=Path(tmp.name)
        tmp.write(contents)
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        os.chmod(temp,mode)
        os.replace(temp,path)
    finally:
        temp.unlink(missing_ok=True)


def verify_server(pid):
    if pid not in get_api_processes():
        raise RuntimeError("API_MUDOU_ANTES_DO_REINICIO")
    if not STARTER.is_file() or STARTER.is_symlink():
        raise RuntimeError("INICIALIZADOR_LOCAL_INSEGURO")
    os.kill(pid,signal.SIGTERM)
    for _ in range(60):
        if pid not in get_api_processes():
            break
        time.sleep(.2)
    else:
        raise RuntimeError("API_ANTERIOR_NAO_ENCERROU")
    completed=subprocess.run(["bash",str(STARTER)],cwd=ROOT,
                             capture_output=True,text=True,timeout=75,check=False)
    if completed.returncode!=0:
        raise RuntimeError("INICIALIZADOR_API_FALHOU")
    if not (http_ok(8505,"/api/overview") and http_ok(8506,"/")
            and http_ok(8506,"/api/overview")):
        raise RuntimeError("API_OU_REACT_INDISPONIVEL_APOS_REINICIO")


def main():
    print("REPARO_RAG_OLLAMA_SEGURO",flush=True)
    source_bytes,mode=checked_library()
    try:
        source=source_bytes.decode("utf-8")
    except UnicodeError as exc:
        raise RuntimeError("BIBLIOTECA_NAO_UTF8") from exc
    if MARKER in source:
        print("BLOCKED: PERFIL_RAG_JA_APLICADO; verifique IA na tela",flush=True)
        return 2
    if not (http_ok(8505,"/api/overview") and http_ok(8506,"/")):
        raise RuntimeError("API_OU_FRONTEND_INDISPONIVEL")
    current=get_api_processes()
    if len(current)!=1:
        raise RuntimeError("PROCESSO_API_NAO_UNICO_"+str(len(current)))
    process=current[0]
    env=api_env(process)
    model=env["BI_KNOWLEDGE_OLLAMA_MODEL"].strip()
    local_url=env["BI_KNOWLEDGE_OLLAMA_URL"].strip()
    if model!="qwen3:1.7b" or local_url not in (
            "", "http://127.0.0.1:11434", "http://localhost:11434"):
        raise RuntimeError("MODELO_OU_URL_LOCAL_NAO_CORRESPONDE")
    try:
        with urlopen("http://127.0.0.1:11434/api/tags",timeout=6) as r:
            tags=json.loads(r.read(500000))
        installed={str(item.get("name")) for item in tags.get("models",[])
                   if isinstance(item,dict)}
    except (OSError,ValueError) as exc:
        raise RuntimeError("OLLAMA_INDISPONIVEL") from exc
    if model not in installed:
        raise RuntimeError("MODELO_CONFIGURADO_NAO_INSTALADO")
    os.environ["BI_KNOWLEDGE_OLLAMA_MODEL"]=model
    os.environ["BI_KNOWLEDGE_OLLAMA_URL"]=local_url or "http://127.0.0.1:11434"
    sys.path.insert(0,str(ROOT/"scripts"))
    import bi_knowledge_library as library
    # Não executar modelo em paralelo com outro diagnóstico.
    selected=None
    selected_source=None
    for profile in PROFILES:
        name=profile[0]
        patched=patch_profile(source,profile)
        print("TESTE_PERFIL="+name,flush=True)
        try:
            valid=candidate_result(library,patched)
        except (OSError,ValueError,TypeError,KeyError,RuntimeError) as exc:
            print("TESTE_RESULTADO=ERRO_"+type(exc).__name__.upper(),flush=True)
            valid=False
        if valid:
            selected=name
            selected_source=patched
            print("TESTE_RESULTADO=SINTESE_REAL_VALIDADA",flush=True)
            break
        print("TESTE_RESULTADO=SEM_SINTESE_APROVEITAVEL",flush=True)
    if selected is None:
        print("BLOCKED: NENHUM_PERFIL_FUNCIONOU; BIBLIOTECA_PRESERVADA",flush=True)
        return 2
    replacement=selected_source.encode("utf-8")
    if LIB.read_bytes()!=source_bytes:
        raise RuntimeError("BIBLIOTECA_MODIFICADA_DURANTE_TESTE")
    if get_api_processes()!=[process]:
        raise RuntimeError("PROCESSO_API_MUDOU_DURANTE_TESTE")
    BACKUP_ROOT.mkdir(parents=True,exist_ok=True,mode=0o700)
    now=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    backup=BACKUP_ROOT/("ollama-rag-adapt-"+now+"-"+sha(source_bytes)[:8])
    backup.mkdir(mode=0o700)
    (backup/"bi_knowledge_library.py").write_bytes(source_bytes)
    manifest={"state":"prepared","profile":selected,
              "old_sha256":sha(source_bytes),"new_sha256":sha(replacement)}
    (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
    written=False
    try:
        if LIB.read_bytes()!=source_bytes:
            raise RuntimeError("BIBLIOTECA_MUDOU_ANTES_DE_GRAVAR")
        atomic_write(LIB,replacement,mode)
        written=True
        verify_server(process)
        manifest["state"]="verified"
        (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
        print("RAG_OLLAMA_CORRIGIDO | PERFIL="+selected,flush=True)
        print("BACKUP="+str(backup.relative_to(ROOT)),flush=True)
        print("API_8505=OK | REACT_8506=OK | MODELO_LOCAL=OK",flush=True)
        print("ABRIR: 8506 > Conhecimento > Conversar com o conhecimento",flush=True)
        return 0
    except BaseException:
        if written and LIB.read_bytes()==replacement:
            atomic_write(LIB,source_bytes,mode)
        manifest["state"]="rolled_back"
        (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
        # Nunca manipular outros processos, arquivos ou PDFs.
        try:
            live=get_api_processes()
            if len(live)==1:
                if live[0]!=process:
                    verify_server(live[0])
                elif not http_ok(8505,"/api/overview"):
                    verify_server(process)
            elif len(live)==0:
                subprocess.run(["bash",str(STARTER)],cwd=ROOT,capture_output=True,
                               text=True,timeout=65,check=False)
        except Exception:
            print("AVISO: verificar API 8505 apos rollback",flush=True)
        raise


if __name__=="__main__":
    try:
        raise SystemExit(main())
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
        print("BLOCKED:",str(exc).splitlines()[0][:180],flush=True)
        raise SystemExit(2)
