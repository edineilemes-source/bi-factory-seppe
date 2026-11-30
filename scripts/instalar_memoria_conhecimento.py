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
KNOWN_MEMORY_REVISIONS=(
    PREVIOUS_MEMORY,
    "2df31f79964e6a25ddfafbf7e6bea252db60f836",
    "8a1d014f57d58211593fcc76edc9a824a0b4af7e",
)
TARGET="origin/feat/conhecimento-busca-multifontes-simples-20261125"
UPDATES=(
    "scripts/serve_bi_factory_api.py",
    "web/bi_factory/src/KnowledgeLibrary.jsx",
    "web/bi_factory/src/ModelKnowledgeContext.jsx",
    "web/bi_factory/src/OfficialKnowledgeSearch.jsx",
)
ADDS=(
    "scripts/bi_knowledge_memory.py",
    "scripts/bi_business_semantics.py",
    "scripts/test_business_semantics.py",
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
    for previous_ref in KNOWN_MEMORY_REVISIONS:
        try:
            if local==remote(previous_ref,path):
                return target
        except (RuntimeError, FileNotFoundError):
            # Os testes também rodam no GitHub Actions, sem o caminho do Codespaces.
            continue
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


def adapt_api(local):
    """Insere somente as quatro rotas de memória na API personalizada.

    Não substitui a API de produto, editor, analytics ou catálogo. A injeção
    acontece no início de _projects_dispatch, antes das rotas antigas, e
    responde apenas aos endpoints novos de memória. Caso não haja um ponto
    de montagem reconhecível, aborta sem modificar arquivos.
    """
    import ast
    import re
    source=local.decode("utf-8")
    marker="BI_MEMORY_COMPAT_HOOK_V1"
    if marker in source:
        return local
    try:
        tree=ast.parse(source)
    except SyntaxError as err:
        raise RuntimeError("API local tem sintaxe inválida; preservada: "+str(err)) from err
    candidates=[node for cls in ast.walk(tree)
                if isinstance(cls,ast.ClassDef)
                for node in cls.body
                if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef))
                and node.name=="_projects_dispatch"]
    if len(candidates)!=1 or isinstance(candidates[0],ast.AsyncFunctionDef):
        raise RuntimeError("Roteador _projects_dispatch não identificado de forma única; API preservada.")
    node=candidates[0]
    lines=source.splitlines(keepends=True)
    line_index=node.body[0].lineno-1 if node.body else node.lineno
    if line_index<0 or line_index>=len(lines):
        raise RuntimeError("Ponto de inserção do roteador não encontrado; API preservada.")
    line=lines[line_index]
    indent=re.match(r"[ \t]*",line).group(0)
    if not indent or "\t" in indent:
        raise RuntimeError("Identação do roteador não reconhecida; API preservada.")
    # A inserção não depende de conteúdo específico do corpo do handler.
    block="""# BI_MEMORY_COMPAT_HOOK_V1 — somente endpoints do Conhecimento
if method in ("GET", "POST"):
    parts = self.path.split("?")[0].strip("/").split("/")
    if (len(parts) == 4 and parts[:2] == ["api", "projects"] and
        parts[3] in ("knowledge-memory", "index-knowledge", "knowledge-context", "ask-knowledge")):
        try:
            import bi_knowledge_memory as knowledge_memory
            if method == "GET" and parts[3] == "knowledge-memory":
                response = knowledge_memory.memory_status(parts[2])
            elif method == "POST":
                size = int(self.headers.get("Content-Length") or "0")
                if not 0 < size <= 16384:
                    raise ValueError("Requisição de conhecimento inválida")
                body = json.loads(self.rfile.read(size))
                if not isinstance(body, dict) or body.get("project_id") != parts[2]:
                    raise ValueError("Projeto inconsistente")
                if parts[3] == "index-knowledge":
                    response = knowledge_memory.index_project(body)
                elif parts[3] == "knowledge-context":
                    response = knowledge_memory.resolve_context(body)
                elif parts[3] == "ask-knowledge":
                    response = knowledge_memory.ask_question(body)
                else:
                    raise ValueError("Operação de conhecimento desconhecida")
            else:
                self._analytics_send({"error": "Método não permitido"}, 405)
                return True
            self._analytics_send(response)
        except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as err:
            self._analytics_send({"error": str(err)}, 400)
        except Exception:
            import logging
            logging.exception("Falha no módulo de memória documental")
            self._analytics_send({"error": "Erro interno no conhecimento"}, 500)
        return True
"""
    patch="".join(indent+piece if piece.strip() else piece
                  for piece in block.splitlines(keepends=True))
    lines.insert(line_index,patch)
    amended="".join(lines)
    try:
        ast.parse(amended)
    except SyntaxError as err:
        raise RuntimeError("Integração da API rejeitada por sintaxe; API preservada: "+str(err)) from err
    return amended.encode("utf-8")


def prepare_api(path,local,old,target):
    """Se a API local for personalizada, adota inclusão mínima segura."""
    if local in (old,target):
        return target
    if local is None:
        raise RuntimeError("API local ausente; preservada.")
    try:
        if local==remote(PREVIOUS_MEMORY,path):
            return target
    except (RuntimeError, FileNotFoundError):
        pass
    return adapt_api(local)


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
            old=remote(BASE,name)
            new=(prepare_api(name,local,old,target) if name=="scripts/serve_bi_factory_api.py"
                 else prepare(name,local,old,target))
        elif local is None or local==target:
            new=target
        elif name=="scripts/instalar_memoria_conhecimento.py":
            # A cópia do próprio instalador deve ser atualizada, pois os
            # testes locais importam este arquivo durante a validação.
            new=target
        else:
            recognized=False
            for previous_ref in KNOWN_MEMORY_REVISIONS:
                try:
                    if local==remote(previous_ref,name):
                        recognized=True
                        break
                except RuntimeError:
                    continue
            if recognized:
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
             "scripts/bi_business_semantics.py",
             "scripts/serve_bi_factory_api.py","scripts/instalar_memoria_conhecimento.py")
        test(sys.executable,"scripts/test_knowledge_memory.py")
        test(sys.executable,"scripts/test_business_semantics.py")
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
