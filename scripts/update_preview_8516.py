#!/usr/bin/env python3
"""Update the existing independent BI Factory preview (legacy script filename) from canonical main."""
import json
import os
from pathlib import Path
import re
import signal
import shutil
import subprocess
import sys
import time
from urllib.request import build_opener,ProxyHandler

ROOT=Path("/workspaces/bi-factory-seppe")
BASE="454cf0ce8899fc0108658351e7918fca623af845"
API_PORT=8509
UI_PORT=8510
PORTS=(API_PORT,UI_PORT)

def git(root,*args):
    return subprocess.check_output(["git",*args],cwd=root,text=True).strip()
def run(root,argv,timeout=300):
    subprocess.run(argv,cwd=root,check=True,timeout=timeout)
def find_preview():
    results=[]
    for block in git(ROOT,"worktree","list","--porcelain").split("\n\n"):
        first=block.splitlines()[0]
        if not first.startswith("worktree "):continue
        p=Path(first[9:])
        if p.parent!=ROOT.parent or not p.name.startswith("bi-factory-consolidada-") or not (p/".venv/bin/python").is_file():continue
        if subprocess.run(["git","merge-base","--is-ancestor",BASE,"HEAD"],cwd=p).returncode==0:
            results.append(p)
    if len(results)!=1:raise RuntimeError("Esperada uma única instalação consolidada; nenhuma alteração executada.")
    return results[0]
def owners(port):
    out=subprocess.check_output(["ss","-H","-ltnp","sport","=",":"+str(port)],text=True)
    pids={int(x) for x in re.findall(r"pid=(\d+)",out)}
    if out.strip() and not pids:raise RuntimeError("Porta ocupada por processo não identificável: "+str(port))
    return pids
def check_process(root,pid,port):
    proc=Path("/proc")/str(pid)
    try:
        cwd=(proc/"cwd").resolve(strict=True);cmd=(proc/"cmdline").read_bytes().split(b"\0")
    except FileNotFoundError:return False
    if cwd not in (root,root/"web/bi_factory"):raise RuntimeError("Processo de outra instalação na porta "+str(port))
    if str(port).encode() not in cmd:raise RuntimeError("Processo sem porta explícita "+str(port))
    if port==API_PORT and not any(b"serve_bi_factory_api.py" in c for c in cmd):raise RuntimeError("API não reconhecida")
    if port==UI_PORT and not any(b"vite" in c for c in cmd):raise RuntimeError("UI não reconhecida")
    return True
def stop_preview(root):
    found=[(p,pid) for p in PORTS for pid in owners(p)]
    for port,pid in found:check_process(root,pid,port)
    for port,pid in found:
        if check_process(root,pid,port):
            try:os.kill(pid,signal.SIGTERM)
            except ProcessLookupError:pass
    for _ in range(40):
        if not any(owners(p) for p in PORTS):return
        time.sleep(.25)
    raise RuntimeError("Serviço não encerrou normalmente; não forçar encerramento.")
def start(root):
    env=dict(os.environ,BI_FACTORY_API_PORT=str(API_PORT),BI_FACTORY_UI_PORT=str(UI_PORT),BI_FACTORY_PYTHON=str(root/".venv/bin/python"),BI_KNOWLEDGE_OLLAMA_MODEL="qwen3:4b")
    logs=root/".local-logs";logs.mkdir(exist_ok=True)
    with (logs/"start-8510.log").open("ab") as f:
        proc=subprocess.Popen(["bash","scripts/start_bi_factory.sh"],cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
    opener=build_opener(ProxyHandler({}))
    for _ in range(60):
        if proc.poll() is not None:break
        try:
            with opener.open(f"http://127.0.0.1:{UI_PORT}/api/projects",timeout=2) as r:
                pid=json.load(r)["projects"][0]["id"]
            with opener.open(f"http://127.0.0.1:{UI_PORT}/api/projects/"+pid+"/visual-knowledge/list",timeout=2) as r:
                assert json.load(r)["model"]=="qwen2.5vl:3b"
            print(f"HOMOLOGACAO_{UI_PORT}_ATIVA | API={API_PORT} | MAIN="+git(root,"rev-parse","HEAD"),flush=True)
            if git(root,"status","--porcelain","--untracked-files=no"):print("AVISO: checkout contém alterações locais preservadas; não é uma cópia de código integralmente limpa.",flush=True)
            return
        except (OSError,ValueError,KeyError,AssertionError):time.sleep(1)
    raise RuntimeError("Falha na inicialização; consulte "+str(logs/"start-8510.log"))
def names(root,*args):
    raw=subprocess.check_output(["git",*args,"-z"],cwd=root)
    return {os.fsdecode(x) for x in raw.split(b"\0") if x}

def preflight_changes(root,target):
    """Keep non-conflicting local edits; refuse actual overlap before stopping."""
    changed=names(root,"diff","--name-only","--no-renames","HEAD",target)
    local=names(root,"diff","--name-only","--no-renames","HEAD")
    # Include staged-only edits even if the working file matches HEAD.
    local.update(names(root,"diff","--cached","--name-only","--no-renames"))
    local.update(names(root,"diff","--name-only","--no-renames"))
    if git(root,"ls-files","--unmerged"):raise RuntimeError("Índice Git contém conflitos não resolvidos.")
    untracked=names(root,"ls-files","--others","--exclude-standard")
    def overlap(a,b):
        return a==b or a.startswith(b+"/") or b.startswith(a+"/")
    conflicts=sorted(a for a in local|untracked if any(overlap(a,b) for b in changed))
    # Git can otherwise overwrite ignored files when a release tracks them.
    for n in names(root,"diff","--name-only","--diff-filter=A","--no-renames","HEAD",target):
        p=root/n
        if p.exists() or p.is_symlink():
            if n not in conflicts:conflicts.append(n)
    if local:
        print("ALTERACOES_LOCAIS_PRESERVADAS="+json.dumps(sorted(local),ensure_ascii=False),flush=True)
    if conflicts:
        print("CONFLITOS_COM_MAIN="+json.dumps(sorted(conflicts),ensure_ascii=False),flush=True)
        raise RuntimeError("Alterações locais coincidem com a atualização; preservar e conciliar esses arquivos.")
    return sorted(changed),local

def main():
    root=find_preview()
    target=git(ROOT,"rev-parse","refs/remotes/origin/main")
    git(ROOT,"show",target+":scripts/bi_knowledge_visual.py")
    if subprocess.run(["git","merge-base","--is-ancestor","HEAD",target],cwd=root).returncode:
        raise RuntimeError("Atualização não é fast-forward.")
    # Only install/rebuild dependencies when the canonical manifests changed.
    changed,local=preflight_changes(root,target)
    stop_preview(root)
    run(root,["git","merge","--ff-only","--no-overwrite-ignore",target])
    if local:print("ATUALIZACAO_COM_ALTERACOES_LOCAIS_PRESERVADAS",flush=True)
    python=str(root/".venv/bin/python")
    if any(x.startswith("requirements") for x in changed):
        run(root,[python,"-m","pip","install","-r","requirements.txt","-r","requirements-knowledge.txt","-r","requirements-backup.txt"],900)
    if any(x in ("web/bi_factory/package.json","web/bi_factory/package-lock.json") for x in changed):
        run(root,["npm","ci","--prefix","web/bi_factory"],600)
    run(root,[python,"-m","pytest","-q","tests/test_local_knowledge_repository.py","-k","not real_ocr"],180)
    run(root,["npm","run","build","--prefix","web/bi_factory"],300)
    start(root)
    print("OCR="+("DISPONIVEL" if shutil.which("tesseract") and shutil.which("pdftoppm") else "DEPENDENCIAS_PENDENTES"),flush=True)
    print("DIAGRAMAS | ollama pull qwen2.5vl:3b (se ainda não instalado)",flush=True)
if __name__=="__main__":
    try:main()
    except (OSError,RuntimeError,subprocess.SubprocessError) as e:
        print("BLOCKED: "+str(e).splitlines()[0],flush=True)
        raise SystemExit(2)
