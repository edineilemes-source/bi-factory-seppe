#!/usr/bin/env python3
"""Instala a consulta assíncrona dos PDFs na UI e API locais com backup/rollback.

Não substitui backend personalizado; injeta apenas duas rotas e import ancorados.
Não toca storage, PDF, banco, produto ou editor. Testa snapshot antes de aplicar.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import ast
import importlib.util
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
from urllib.request import urlopen

ROOT=Path("/workspaces/bi-factory-seppe")
BRANCH_LOCAL="teste/cadastro-filtros-20261113"
REF="refs/bi-factory-bridge-v2/knowledge-async"
BASELINE="af4d9428d7068a00c968249f10800ddfbdd67baf"
API="scripts/serve_bi_factory_api.py"
CHAT="web/bi_factory/src/KnowledgeChat.jsx"
WORKER="scripts/bi_knowledge_async.py"
TARGETS=(WORKER,CHAT,API)
BACKUPS=ROOT/".git/bi-factory-bridge-v2/backups"

def run(args,timeout=45,cwd=ROOT,check=True):
    proc=subprocess.run(args,cwd=cwd,capture_output=True,timeout=timeout,check=False)
    if check and proc.returncode:
        raise RuntimeError("PROCESSO_FALHOU_"+args[0].upper())
    return proc

def git(*args):
    return run(["git",*args],timeout=60).stdout.decode().strip()

def authorized_ref():
    if not (ROOT/".git").is_dir():
        raise RuntimeError("CHECKOUT_NAO_ENCONTRADO")
    if git("branch","--show-current")!=BRANCH_LOCAL:
        raise RuntimeError("BRANCH_LOCAL_DIVERGENTE")
    origin=git("remote","get-url","origin").rstrip("/")
    if origin.endswith(".git"):
        origin=origin[:-4]
    if origin not in ("https://github.com/edineilemes-source/bi-factory-seppe",
                     "git@github.com:edineilemes-source/bi-factory-seppe"):
        raise RuntimeError("ORIGEM_NAO_AUTORIZADA")
    sha=git("rev-parse","--verify",REF+"^{commit}")
    if not re.fullmatch("[0-9a-f]{40}",sha):
        raise RuntimeError("REF_NAO_VERIFICADA")
    return sha

def remote(sha,path):
    if path not in (CHAT,WORKER,"scripts/bi_factory_local_candidate.py"):
        raise RuntimeError("CAMINHO_REMOTO_NAO_AUTORIZADO")
    data=run(["git","show",sha+":"+path]).stdout
    if not data or len(data)>200000:
        raise RuntimeError("ARQUIVO_REMOTO_INVALIDO")
    return data

def local(path):
    path=ROOT/path
    if path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise RuntimeError("CAMINHO_LOCAL_INSEGURO")
    if not path.exists():
        return None
    if not path.is_file() or path.stat().st_size>3000000:
        raise RuntimeError("ARQUIVO_LOCAL_INVALIDO")
    return path.read_bytes()

def patch_api(source):
    """Encaixa roteador na entrada do dispatcher, sem depender de rotas antigas.

    Analisa a AST local. Não exige a presença literal de ask-knowledge:
    outras versões da API podem usar funções ou roteamento personalizado.
    Apenas acrescenta uma chamada no início de _projects_dispatch e um import.
    """
    marker="# BI_KNOWLEDGE_ASYNC_DISPATCH_V3"
    call="knowledge_async.dispatch_request(self, method)"
    new_import="import bi_knowledge_async as knowledge_async"
    if marker in source:
        if (source.count(marker)==1 and source.count(call)==1
                and source.count(new_import)==1):
            compile(source,API,"exec")
            return source
        raise RuntimeError("PATCH_API_PREEXISTENTE_AMBIGUO")
    if call in source or new_import in source:
        raise RuntimeError("PATCH_API_PARCIAL_NAO_ALTERADO")
    tree=ast.parse(source,filename=API)
    handlers=[n for n in tree.body if isinstance(n,ast.ClassDef)
              and n.name=="Handler"]
    if len(handlers)!=1:
        raise RuntimeError("ESTRUTURA_API_HANDLER_"+str(len(handlers)))
    handler=handlers[0]
    methods={}
    for child in handler.body:
        if isinstance(child,(ast.FunctionDef,ast.AsyncFunctionDef)):
            methods.setdefault(child.name,[]).append(child)
    for name in ("_projects_dispatch","_analytics_send","do_GET","do_POST"):
        if len(methods.get(name,[]))!=1:
            raise RuntimeError("ESTRUTURA_API_METODO_"+name)
    target=methods["_projects_dispatch"][0]
    if not isinstance(target,ast.FunctionDef):
        raise RuntimeError("DISPATCH_NAO_SINCRONO")
    args=[a.arg for a in target.args.posonlyargs+target.args.args]
    if args != ["self","method"] or target.args.kwarg or target.args.vararg:
        raise RuntimeError("ASSINATURA_DISPATCH_DESCONHECIDA")
    # A integração só pode ser aplicada se GET e POST já passarem pelo
    # dispatcher conhecido. Caso contrário, não temos garantia de uso.
    for name in ("do_GET","do_POST"):
        calls=[node for node in ast.walk(methods[name][0])
               if isinstance(node,ast.Call)
               and isinstance(node.func,ast.Attribute)
               and isinstance(node.func.value,ast.Name)
               and node.func.value.id=="self"
               and node.func.attr=="_projects_dispatch"]
        if len(calls)!=1:
            raise RuntimeError("DISPATCH_NAO_CONECTADO_"+name)
    imports=[n for n in tree.body if isinstance(n,ast.Import)
             and any(a.name=="bi_knowledge_memory" and
                     a.asname=="knowledge_memory" for a in n.names)]
    if not imports:
        raise RuntimeError("IMPORT_MEMORIA_GLOBAL_AUSENTE")
    # Insert after a docstring if one is declared, otherwise before the
    # first executable statement; preserve all other code and all imports.
    if not target.body:
        raise RuntimeError("DISPATCH_VAZIO")
    lines=source.splitlines(keepends=True)
    first=target.body[0]
    docstring=(isinstance(first,ast.Expr)
               and isinstance(first.value,(ast.Constant,))
               and isinstance(first.value.value,str))
    index=first.end_lineno if docstring else first.lineno-1
    next_stmt=target.body[1] if docstring and len(target.body)>1 else first
    indent=re.match(r'^([ \t]+)',lines[next_stmt.lineno-1])
    if not indent or len(indent.group(1))<4:
        raise RuntimeError("DISPATCH_INDENTACAO_DESCONHECIDA")
    prefix=indent.group(1)
    snippet=(prefix+marker+"\n"
             +prefix+"if "+call+":\n"
             +prefix+"    return True\n")
    changes=[(index,snippet),(imports[0].end_lineno,new_import+"\n")]
    for position,text_insert in sorted(changes,reverse=True):
        lines.insert(position,text_insert)
    modified="".join(lines)
    compile(modified,API,"exec")
    if modified.count(marker)!=1 or modified.count(call)!=1:
        raise RuntimeError("PATCH_API_INCOMPLETO")
    return modified


def write_atomic(path,data):
    target=ROOT/path
    target.parent.mkdir(parents=True,exist_ok=True)
    mode=stat.S_IMODE(target.stat().st_mode) if target.exists() else 0o644
    with tempfile.NamedTemporaryFile(dir=target.parent,delete=False) as f:
        temp=Path(f.name)
        f.write(data)
    try:
        os.chmod(temp,mode)
        os.replace(temp,target)
    finally:
        temp.unlink(missing_ok=True)

def sha(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None

def service_pids():
    matches=[]
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            cmd=(p/"cmdline").read_bytes().replace(b"\0",b" ").decode(errors="replace")
            if "scripts/serve_bi_factory_api.py" not in cmd:
                continue
            if (p/"cwd").resolve()!=ROOT:
                continue
            matches.append(int(p.name))
        except (OSError,ValueError):
            pass
    return matches

def healthy(port,path):
    try:
        with urlopen("http://127.0.0.1:"+str(port)+path,timeout=6) as res:
            return res.status==200
    except OSError:
        return False

def restart_api(original_pid):
    if original_pid is not None:
        os.kill(original_pid,signal.SIGTERM)
        for _ in range(40):
            if original_pid not in service_pids():
                break
            time.sleep(.2)
        else:
            raise RuntimeError("API_ANTERIOR_NAO_ENCERROU")
    starter=ROOT/"scripts/start_bi_factory_codespaces.sh"
    if not starter.is_file() or starter.is_symlink():
        raise RuntimeError("STARTER_INSEGURO")
    started=run(["bash",str(starter)],timeout=65,check=False)
    if started.returncode:
        raise RuntimeError("INICIALIZADOR_API_FALHOU")
    if not (healthy(8505,"/api/overview") and healthy(8506,"/") and
            healthy(8506,"/visual-editor/official-8507/index.html")):
        raise RuntimeError("SERVICO_APOS_REINICIO_FALHOU")

def installed_route():
    # Requisita apenas identificador inexistente, SEM consultar PDFs/modelo.
    endpoint="/api/projects/pmcg-financas-publicas/ask-knowledge-jobs/"+("0"*32)
    with urlopen("http://127.0.0.1:8505"+endpoint,timeout=6) as resp:
        data=json.load(resp)
        return resp.status==200 and data.get("status")=="expired"

def install():
    sha_remote=authorized_ref()
    if not (healthy(8505,"/api/overview") and healthy(8506,"/")):
        raise RuntimeError("SERVICOS_8505_8506_NAO_SAUDAVEIS")
    pids=service_pids()
    if len(pids)!=1:
        raise RuntimeError("PROCESSO_API_8505_NAO_UNICO")
    old={name:local(name) for name in TARGETS}
    if old[API] is None or old[CHAT] is None:
        raise RuntimeError("CHAT_OU_API_AUSENTE")
    original_chat=run(["git","show",BASELINE+":"+CHAT]).stdout
    new_chat=remote(sha_remote,CHAT)
    new_worker=remote(sha_remote,WORKER)
    if old[CHAT] not in (original_chat,new_chat):
        raise RuntimeError("CHAT_LOCAL_MODIFICADO; preservar personalizacao")
    if old[WORKER] not in (None,new_worker):
        raise RuntimeError("WORKER_LOCAL_MODIFICADO; preservar personalizacao")
    try:
        new_api=patch_api(old[API].decode()).encode()
        compile(new_api.decode(),API,"exec")
        compile(new_worker.decode(),WORKER,"exec")
    except (UnicodeError,SyntaxError) as e:
        raise RuntimeError("PATCH_PYTHON_INVALIDO") from e
    proposed={CHAT:new_chat,WORKER:new_worker,API:new_api}
    changed={n:data for n,data in proposed.items() if data!=old[n]}
    if not changed:
        if not installed_route():
            raise RuntimeError("ARQUIVOS_PRESENTES_MAS_API_DESATUALIZADA")
        print("CONHECIMENTO_ASYNC_JA_APLICADO | rotas funcionais")
        return
    # Candidato de compilação usa apenas arquivos de código, nunca storage.
    with tempfile.TemporaryDirectory(prefix="bi-knowledge-async-") as temp:
        temp=Path(temp)
        module_path=temp/"candidate.py"
        module_path.write_bytes(remote(sha_remote,"scripts/bi_factory_local_candidate.py"))
        spec=importlib.util.spec_from_file_location("bi_candidate",module_path)
        helper=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(helper)
        candidate=temp/"candidate"
        candidate.mkdir()
        helper.copy_local(ROOT,candidate)
        for name,contents in proposed.items():
            dest=candidate/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(contents)
        log=temp/"build.log"
        helper.run_static_checks(candidate,log)
    back=BACKUPS/("knowledge-async-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")+"-"+sha_remote[:8])
    back.mkdir(parents=True,exist_ok=False,mode=0o700)
    manifest={"remote_sha":sha_remote,"state":"prepared","files":{}}
    for name in changed:
        manifest["files"][name]={"old":sha(old[name]),"new":sha(changed[name])}
        if old[name] is not None:
            old_file=back/"original"/name
            old_file.parent.mkdir(parents=True,exist_ok=True)
            old_file.write_bytes(old[name])
    (back/"manifest.json").write_text(json.dumps(manifest,indent=2))
    written=[]
    try:
        # Alterar import da API por último, depois que o módulo já existe.
        for name in (WORKER,CHAT,API):
            if name not in changed:continue
            if local(name)!=old[name]:
                raise RuntimeError("CHECKOUT_MUDOU_DURANTE_APLICACAO")
            write_atomic(name,changed[name])
            written.append(name)
        restart_api(pids[0])
        if not installed_route():
            raise RuntimeError("ROTA_ASYNC_NAO_RESPONDEU")
        manifest["state"]="verified"
        (back/"manifest.json").write_text(json.dumps(manifest,indent=2))
        print("CONHECIMENTO_ASYNC_APLICADO | Python, Vite, API 8505, UI 8506, Editor 8507 OK")
        print("BACKUP:",back.relative_to(ROOT))
        print("ABRIR: porta 8506 > Conhecimento > Conversar com o conhecimento")
    except BaseException:
        for name in reversed(written):
            if local(name)!=changed[name]:
                continue
            if old[name] is None:
                (ROOT/name).unlink(missing_ok=True)
            else:
                write_atomic(name,old[name])
        manifest["state"]="rolled_back"
        (back/"manifest.json").write_text(json.dumps(manifest,indent=2))
        try:
            current=service_pids()
            if len(current)==1:
                restart_api(current[0])
            elif not current:
                restart_api(None)
        except Exception:
            print("AVISO: reinício pós-rollback não confirmado; verifique API 8505",file=sys.stderr)
        raise

if __name__=="__main__":
    try:
        install()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError,ImportError) as exc:
        print("BLOCKED:",str(exc).splitlines()[0][:200])
        raise SystemExit(1)
