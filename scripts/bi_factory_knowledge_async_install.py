#!/usr/bin/env python3
"""Instala a consulta assíncrona dos PDFs na UI e API locais com backup/rollback.

Não substitui backend personalizado; injeta apenas duas rotas e import ancorados.
Não toca storage, PDF, banco, produto ou editor. Testa snapshot antes de aplicar.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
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

def _route_anchor(source, route, *, method=None):
    """Encontra um único elif conhecido por semântica, sem fixar espaços/aspas.

    Não aceita rotas em outros métodos nem guarda-código arbitrário. O endpoint
    original deve continuar contendo a chamada conhecida no corpo do ramo.
    """
    found=[]
    lines=source.splitlines(keepends=True)
    offset=0
    for number,line in enumerate(lines):
        line_start=offset
        offset+=len(line)
        match=re.match(r'^([ \t]*)elif[ \t]+(.+?)[ \t]*:[ \t]*(?:#.*)?(?:\r?\n)?$',line)
        if not match:
            continue
        indent,test=match.groups()
        if not re.search(r'(?<![\w])["\']'+re.escape(route)+r'["\']',test):
            continue
        normalized=re.sub(r'\s+','',test)
        if "len(parts)==4" not in normalized:
            continue
        if not re.search(r'parts\[3\]==["\']'+re.escape(route)+r'["\']',normalized):
            continue
        if method is None:
            if "method" in normalized:
                continue
            expected_call="knowledge_memory.memory_status("
        else:
            if not re.search(r'method==["\']'+re.escape(method)+r'["\']',normalized):
                continue
            expected_call="knowledge_memory.ask_question("
        next_body=[]
        for line_after in lines[number+1:]:
            if line_after.strip() and len(line_after)-len(line_after.lstrip())<=len(indent):
                break
            next_body.append(line_after)
        if expected_call not in "".join(next_body):
            continue
        found.append((line_start,indent))
    if len(found)!=1:
        raise RuntimeError("ANCORAS_API_DESCONHECIDAS_"+route.replace("-","_").upper()
                           +"_"+str(len(found)))
    return found[0]


def patch_api(source):
    """Acrescenta duas rotas apenas na cadeia de Conhecimento já reconhecida."""
    if "import bi_knowledge_async as knowledge_async" in source:
        if source.count("knowledge_async.submit(")!=1 or source.count("knowledge_async.status(")!=1:
            raise RuntimeError("PATCH_API_PREEXISTENTE_AMBIGUO")
        return source
    # Aceita imports idênticos repetidos no backend personalizado, mas insere
    # a nova dependência uma única vez e somente após um import em nível global.
    # Nunca remover ou reordenar imports existentes: mudanças locais ficam intactas.
    imports=re.findall(r'(?m)^([ \t]*)import[ \t]+bi_knowledge_memory'
                       r'[ \t]+as[ \t]+knowledge_memory[ \t]*(?:#.*)?
    # Garantir que ambas as rotas se encontram na função de projetos, não no
    # catálogo fiscal ou em outro controlador com strings parecidas.
    beginning=source.find("def _projects_dispatch(")
    ending=source.find("def _analytics_send(",beginning)
    if beginning<0 or ending<0:
        raise RuntimeError("ANCORAS_API_DESCONHECIDAS_DISPATCH")
    scope=source[beginning:ending]
    _route_anchor(scope,"knowledge-memory")
    _route_anchor(scope,"ask-knowledge",method="POST")
    # Trabalhar de trás para frente para que offsets anteriores não mudem.
    get_position,get_indent=_route_anchor(source,"knowledge-memory")
    post_position,post_indent=_route_anchor(source,"ask-knowledge",method="POST")
    changes=[
        (get_position,
         get_indent+'elif len(parts) == 5 and parts[3] == "ask-knowledge-jobs":\n'
         +get_indent+'    result = knowledge_async.status(parts[2],parts[4])\n'),
        (post_position,
         post_indent+'elif method == "POST" and len(parts) == 4 and parts[3] == "ask-knowledge-jobs":\n'
         +post_indent+'    if data.get("project_id")!=parts[2]:raise ValueError("Projeto inconsistente")\n'
         +post_indent+'    result=knowledge_async.submit(data)\n'),
    ]
    for position,new_text in sorted(changes,reverse=True):
        source=source[:position]+new_text+source[position:]
    import_match=re.search(r'(?m)^import[ \t]+bi_knowledge_memory'
                           r'[ \t]+as[ \t]+knowledge_memory[ \t]*(?:#.*)?
    source=(source[:import_match.end()]+"\n"+import_match.group(1)
            +"import bi_knowledge_async as knowledge_async"
            +source[import_match.end():])
    if source.count("knowledge_async.submit(")!=1 or source.count("knowledge_async.status(")!=1:
        raise RuntimeError("PATCH_API_INCOMPLETO")
    compile(source,API,"exec")
    return source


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
,source)
    if not imports or "" not in imports:
        raise RuntimeError("ANCORAS_API_DESCONHECIDAS_IMPORT_GLOBAL_"+str(len(imports)))
    # Garantir que ambas as rotas se encontram na função de projetos, não no
    # catálogo fiscal ou em outro controlador com strings parecidas.
    beginning=source.find("def _projects_dispatch(")
    ending=source.find("def _analytics_send(",beginning)
    if beginning<0 or ending<0:
        raise RuntimeError("ANCORAS_API_DESCONHECIDAS_DISPATCH")
    scope=source[beginning:ending]
    _route_anchor(scope,"knowledge-memory")
    _route_anchor(scope,"ask-knowledge",method="POST")
    # Trabalhar de trás para frente para que offsets anteriores não mudem.
    get_position,get_indent=_route_anchor(source,"knowledge-memory")
    post_position,post_indent=_route_anchor(source,"ask-knowledge",method="POST")
    changes=[
        (get_position,
         get_indent+'elif len(parts) == 5 and parts[3] == "ask-knowledge-jobs":\n'
         +get_indent+'    result = knowledge_async.status(parts[2],parts[4])\n'),
        (post_position,
         post_indent+'elif method == "POST" and len(parts) == 4 and parts[3] == "ask-knowledge-jobs":\n'
         +post_indent+'    if data.get("project_id")!=parts[2]:raise ValueError("Projeto inconsistente")\n'
         +post_indent+'    result=knowledge_async.submit(data)\n'),
    ]
    for position,new_text in sorted(changes,reverse=True):
        source=source[:position]+new_text+source[position:]
    import_match=re.search(r'(?m)^([ \t]*)import[ \t]+bi_knowledge_memory'
                           r'[ \t]+as[ \t]+knowledge_memory[ \t]*(?:#.*)?$',source)
    source=(source[:import_match.end()]+"\n"+import_match.group(1)
            +"import bi_knowledge_async as knowledge_async"
            +source[import_match.end():])
    if source.count("knowledge_async.submit(")!=1 or source.count("knowledge_async.status(")!=1:
        raise RuntimeError("PATCH_API_INCOMPLETO")
    compile(source,API,"exec")
    return source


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
,source)
    source=(source[:import_match.end()]+"\n"+import_match.group(1)
            +"import bi_knowledge_async as knowledge_async"
            +source[import_match.end():])
    if source.count("knowledge_async.submit(")!=1 or source.count("knowledge_async.status(")!=1:
        raise RuntimeError("PATCH_API_INCOMPLETO")
    compile(source,API,"exec")
    return source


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
,source)
    if not imports or "" not in imports:
        raise RuntimeError("ANCORAS_API_DESCONHECIDAS_IMPORT_GLOBAL_"+str(len(imports)))
    # Garantir que ambas as rotas se encontram na função de projetos, não no
    # catálogo fiscal ou em outro controlador com strings parecidas.
    beginning=source.find("def _projects_dispatch(")
    ending=source.find("def _analytics_send(",beginning)
    if beginning<0 or ending<0:
        raise RuntimeError("ANCORAS_API_DESCONHECIDAS_DISPATCH")
    scope=source[beginning:ending]
    _route_anchor(scope,"knowledge-memory")
    _route_anchor(scope,"ask-knowledge",method="POST")
    # Trabalhar de trás para frente para que offsets anteriores não mudem.
    get_position,get_indent=_route_anchor(source,"knowledge-memory")
    post_position,post_indent=_route_anchor(source,"ask-knowledge",method="POST")
    changes=[
        (get_position,
         get_indent+'elif len(parts) == 5 and parts[3] == "ask-knowledge-jobs":\n'
         +get_indent+'    result = knowledge_async.status(parts[2],parts[4])\n'),
        (post_position,
         post_indent+'elif method == "POST" and len(parts) == 4 and parts[3] == "ask-knowledge-jobs":\n'
         +post_indent+'    if data.get("project_id")!=parts[2]:raise ValueError("Projeto inconsistente")\n'
         +post_indent+'    result=knowledge_async.submit(data)\n'),
    ]
    for position,new_text in sorted(changes,reverse=True):
        source=source[:position]+new_text+source[position:]
    import_match=re.search(r'(?m)^([ \t]*)import[ \t]+bi_knowledge_memory'
                           r'[ \t]+as[ \t]+knowledge_memory[ \t]*(?:#.*)?$',source)
    source=(source[:import_match.end()]+"\n"+import_match.group(1)
            +"import bi_knowledge_async as knowledge_async"
            +source[import_match.end():])
    if source.count("knowledge_async.submit(")!=1 or source.count("knowledge_async.status(")!=1:
        raise RuntimeError("PATCH_API_INCOMPLETO")
    compile(source,API,"exec")
    return source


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
