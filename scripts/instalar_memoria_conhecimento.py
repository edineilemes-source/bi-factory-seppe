#!/usr/bin/env python3
"""Instalador isolado da memória documental do BI Factory SEPPE.

Executar a partir da branch remota por git show ... | python3 -.
Não troca a branch, não reescreve storage/, não apaga PDFs nem produtos.
Faz merge de três vias e interrompe antes de escrever em caso de conflito.
Em falhas de teste/build, restaura arquivos modificados. Salva backup em .git.
"""
from datetime import datetime
from pathlib import Path
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT=Path("/workspaces/bi-factory-seppe")
BASE="a82c6222bfe45abea2f630c963ca8b92875ebeb2"
PREVIOUS_MEMORY="4cd8f33e6205f877dec01df08ea34a1daf3c1eaf"
TARGET="origin/feat/conhecimento-busca-multifontes-simples-20261125"
UPDATES=(
    "scripts/serve_bi_factory_api.py",
    "web/bi_factory/src/KnowledgeLibrary.jsx",
    "web/bi_factory/src/ModelKnowledgeContext.jsx",
    "web/bi_factory/src/OfficialKnowledgeSearch.jsx",
)
ADDS=(
    "scripts/bi_knowledge_memory.py",
    "scripts/test_knowledge_memory.py",
    "scripts/test_instalar_memoria_conhecimento.py",
    "web/bi_factory/src/KnowledgeQuestions.jsx",
    "scripts/instalar_memoria_conhecimento.py",
)

def remote(ref,path):
    proc=subprocess.run(["git","show",ref+":"+path],cwd=ROOT,
                        capture_output=True)
    if proc.returncode:
        raise RuntimeError("Arquivo remoto indisponível: "+ref+":"+path)
    return proc.stdout

def prepare(path,local,old,target):
    if local==target or local==old:
        return target
    if local is None:
        raise RuntimeError("Arquivo existente não encontrado: "+path)
    # Aceita a instalação anterior da Memória, sem tratar como personalização
    # as modificações legítimas feitas no módulo e na API pela etapa anterior.
    try:
        if local==remote(PREVIOUS_MEMORY,path):
            return target
    except (RuntimeError, FileNotFoundError):
        # Os testes também rodam no GitHub Actions, sem o caminho do Codespaces.
        pass
    with tempfile.TemporaryDirectory(prefix="bi-memory-merge-") as t:
        names=[Path(t)/str(i) for i in range(3)]
        for dst,data in zip(names,(local,old,target)):
            dst.write_bytes(data)
        # merge-file usa: arquivo corrente, base comum, versão nova.
        result=subprocess.run(["git","merge-file","-p","--diff3",*(str(p) for p in names)],
                              capture_output=True)
    if result.returncode!=0 or b"<<<<<<< " in result.stdout:
        raise RuntimeError("Conflito de personalização preservado: "+path+
                           ". Nenhum arquivo foi modificado.")
    return result.stdout

def test(*args,cwd=ROOT):
    env=os.environ.copy()
    deps=str(ROOT/".git"/"knowledge-deps")
    env["PYTHONPATH"]=deps+(os.pathsep+env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    subprocess.run(args,cwd=cwd,check=True,env=env)

def is_open(port):
    try:
        with socket.create_connection(("127.0.0.1",port),timeout=.5):
            return True
    except OSError:
        return False

def main():
    if not (ROOT/".git").exists():
        raise RuntimeError("Codespaces do BI Factory não identificado.")
    subprocess.run(["git","fetch","origin",TARGET.removeprefix("origin/")],
                   cwd=ROOT,check=True)
    subprocess.run(["git","cat-file","-e",BASE+"^{commit}"],
                   cwd=ROOT,check=True,stdout=subprocess.DEVNULL)
    staged={}
    for name in (*UPDATES,*ADDS):
        path=ROOT/name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise RuntimeError("Caminho local inseguro: "+name)
        local=path.read_bytes() if path.is_file() else None
        target=remote(TARGET,name)
        if name in UPDATES:
            new=prepare(name,local,remote(BASE,name),target)
        elif local is None or local==target:
            new=target
        elif name=="scripts/instalar_memoria_conhecimento.py":
            # A cópia do próprio instalador deve ser atualizada, pois os
            # testes locais importam este arquivo durante a validação.
            new=target
        else:
            try:
                previous=remote(PREVIOUS_MEMORY,name)
            except RuntimeError:
                previous=None
            if previous is not None and local==previous:
                new=target
            else:
                raise RuntimeError("Novo arquivo local divergente e preservado: "+name)
        if new!=local:
            staged[name]=(local,new)
        print(("PREPARADO: " if new!=local else "JÁ INSTALADO: ")+name,flush=True)
    backup=ROOT/".git"/"backups"/("memoria-"+datetime.now().strftime("%Y%m%d-%H%M%S"))
    changed=[]
    try:
        for name,(old,new) in staged.items():
            dest=ROOT/name
            if old is not None:
                original=backup/name
                original.parent.mkdir(parents=True,exist_ok=True)
                original.write_bytes(old)
            dest.parent.mkdir(parents=True,exist_ok=True)
            fd,temp=tempfile.mkstemp(prefix=".memory-",dir=dest.parent)
            with os.fdopen(fd,"wb") as output:
                output.write(new)
                output.flush()
                os.fsync(output.fileno())
            if dest.exists():
                os.chmod(temp,dest.stat().st_mode&0o777)
            os.replace(temp,dest)
            changed.append(name)
        test(sys.executable,"-m","py_compile",
             "scripts/bi_knowledge_library.py","scripts/bi_knowledge_memory.py",
             "scripts/serve_bi_factory_api.py","scripts/instalar_memoria_conhecimento.py")
        test(sys.executable,"scripts/test_knowledge_memory.py")
        test(sys.executable,"scripts/test_instalar_memoria_conhecimento.py")
        test(sys.executable,"scripts/test_knowledge_library.py")
        web=ROOT/"web"/"bi_factory"
        if not (web/"node_modules"/".bin"/"vite").exists():
            test("npm","ci",cwd=web)
        test("npm","run","build",cwd=web)
    except Exception:
        for name in reversed(changed):
            old=staged[name][0]
            dest=ROOT/name
            if old is None:
                dest.unlink(missing_ok=True)
            else:
                dest.write_bytes(old)
        raise
    if backup.exists():
        print("BACKUP: "+str(backup),flush=True)
    # Reinicia somente a API desta aplicação, não toca no editor 8507.
    if is_open(8505):
        pids=[]
        for candidate in Path("/proc").iterdir():
            if not candidate.name.isdecimal():
                continue
            try:
                cmd=(candidate/"cmdline").read_bytes().replace(b"\0",b" ").decode()
                if ("scripts/serve_bi_factory_api.py" in cmd and
                    (candidate/"cwd").resolve()==ROOT):
                    pids.append(int(candidate.name))
            except (OSError,PermissionError,ValueError):
                continue
        if len(pids)!=1:
            print("API 8505 não identificada com segurança; arquivos prontos, reinicialização manual necessária.")
            return
        os.kill(pids[0],signal.SIGTERM)
        for _ in range(40):
            if not is_open(8505):
                break
            time.sleep(.2)
        if is_open(8505):
            raise RuntimeError("A API 8505 não liberou a porta; reinicialização manual necessária.")
    test("bash","scripts/start_bi_factory_codespaces.sh")
    pid="pmcg-financas-publicas"
    with urllib.request.urlopen("http://127.0.0.1:8505/api/projects/"+pid+"/knowledge-memory",
                                timeout=10) as reply:
        status=json.load(reply)
        if status.get("project_id")!=pid:
            raise RuntimeError("API de memória não responde no projeto esperado.")
    print("OK: memória e perguntas aos PDFs instaladas. Abra 8506 > Conhecimento.")
    print("Modelagem usa o índice automaticamente. PDF, lixeira, dados e editor 8507 preservados.")

if __name__=="__main__":
    try:
        main()
    except Exception as error:
        print("ERRO: "+str(error),file=sys.stderr)
        sys.exit(1)
