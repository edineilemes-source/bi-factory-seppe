#!/usr/bin/env python3
"""Update the existing independent 8516 installation from canonical main."""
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
PORTS=(8515,8516)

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
    if port==8515 and not any(b"serve_bi_factory_api.py" in c for c in cmd):raise RuntimeError("API não reconhecida")
    if port==8516 and not any(b"vite" in c for c in cmd):raise RuntimeError("UI não reconhecida")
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
    env=dict(os.environ,BI_FACTORY_API_PORT="8515",BI_FACTORY_UI_PORT="8516",BI_FACTORY_PYTHON=str(root/".venv/bin/python"),BI_KNOWLEDGE_OLLAMA_MODEL="qwen3:4b")
    logs=root/".local-logs";logs.mkdir(exist_ok=True)
    with (logs/"start-8516.log").open("ab") as f:
        proc=subprocess.Popen(["bash","scripts/start_bi_factory.sh"],cwd=root,env=env,stdin=subprocess.DEVNULL,stdout=f,stderr=subprocess.STDOUT,start_new_session=True)
    opener=build_opener(ProxyHandler({}))
    for _ in range(60):
        if proc.poll() is not None:break
        try:
            with opener.open("http://127.0.0.1:8516/api/projects",timeout=2) as r:
                pid=json.load(r)["projects"][0]["id"]
            with opener.open("http://127.0.0.1:8516/api/projects/"+pid+"/visual-knowledge/list",timeout=2) as r:
                assert json.load(r)["model"]=="qwen2.5vl:3b"
            print("HOMOLOGACAO_8516_ATIVA | MAIN="+git(root,"rev-parse","HEAD"),flush=True)
            return
        except (OSError,ValueError,KeyError,AssertionError):time.sleep(1)
    raise RuntimeError("Falha na inicialização; consulte "+str(logs/"start-8516.log"))
def main():
    root=find_preview()
    if git(root,"status","--porcelain","--untracked-files=no"):raise RuntimeError("Código de homologação tem alterações locais; não sobrescrever.")
    target=git(ROOT,"rev-parse","refs/remotes/origin/main")
    git(ROOT,"show",target+":scripts/bi_knowledge_visual.py")
    if subprocess.run(["git","merge-base","--is-ancestor","HEAD",target],cwd=root).returncode:
        raise RuntimeError("Atualização não é fast-forward.")
    # Only install/rebuild dependencies when the canonical manifests changed.
    changed=git(root,"diff","--name-only","HEAD",target).splitlines()
    stop_preview(root)
    run(root,["git","merge","--ff-only",target])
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
