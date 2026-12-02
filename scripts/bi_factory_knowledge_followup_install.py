#!/usr/bin/env python3
"""Instala conversa com campo abaixo das respostas e optimizações conservadoras.

Usar dentro do Codespaces via git show REF:scripts/bi_factory_knowledge_followup_install.py | python3 -u -
- UI é fundida em memória por 3-way merge (local/base/new), nunca substituição cega;
- Backend recebe só 'keep_alive':'10m', sem tocar no perfil COMPACTO_2;
- backups privados + rollback; testes de sintaxe antes de gravar.
"""
from __future__ import annotations
import ast
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen

ROOT=Path("/workspaces/bi-factory-seppe")
BRANCH="teste/cadastro-filtros-20261113"
SOURCE_REF="refs/bi-factory-bridge-v2/knowledge-ux"
CHAT="web/bi_factory/src/KnowledgeChat.jsx"
CSS="web/bi_factory/src/knowledge-workspace.css"
LIB="scripts/bi_knowledge_library.py"
BASE_BLOBS={
    CHAT:"32bccb080093b3f8252da34cc35b5f148e96a9b1",
    CSS:"b48ffeeb9ef3df8d948b6184181d8bab10d4bd08",
}
BACKUP_ROOT=ROOT/".git/bi-factory-bridge-v2/backups"
STARTER=ROOT/"scripts/start_bi_factory_codespaces.sh"
UI_MARKER="BI_KNOWLEDGE_FOLLOWUP_V1"
KEEP_WARM_MARKER="BI_FACTORY_OLLAMA_KEEP_WARM_V1"


def call(args,cwd=ROOT,timeout=30):
    return subprocess.run(args,cwd=cwd,capture_output=True,check=False,timeout=timeout)


def secure_local(name):
    path=ROOT/name
    if not path.is_file() or path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise RuntimeError("ARQUIVO_LOCAL_DESCONHECIDO_"+path.name)
    if path.stat().st_size>300_000:
        raise RuntimeError("ARQUIVO_LOCAL_GRANDE_"+path.name)
    return path


def git_blob(blob):
    x=call(["git","cat-file","blob",blob])
    if x.returncode!=0:raise RuntimeError("BASE_GIT_NAO_ENCONTRADA")
    return x.stdout


def remote(name):
    x=call(["git","show",SOURCE_REF+":"+name])
    if x.returncode!=0:raise RuntimeError("CODIGO_REMOTO_NAO_ENCONTRADO_"+Path(name).name)
    return x.stdout


def merge_ui(name,current,base,updated):
    if current==updated:return current
    # Nunca atualizar UI por substituição integral se houver edições locais.
    # diff3 aplica mudanças do GitHub e preserva customizações disjuntas,
    # bloqueando colisões na mesma região do código.
    with tempfile.TemporaryDirectory(prefix="seppe-knowledge-ui-") as folder:
        root=Path(folder)
        paths=[root/"local",root/"base",root/"remote"]
        for p,data in zip(paths,[current,base,updated]):
            p.write_bytes(data)
        res=call(["git","merge-file","-p",*map(str,paths)],cwd=root,timeout=15)
    if res.returncode!=0 or b"<<<<<<<" in res.stdout or b">>>>>>>" in res.stdout:
        raise RuntimeError("CONFLITO_UI_LOCAL_"+Path(name).name)
    merged=res.stdout
    if not merged:
        raise RuntimeError("MERGE_UI_VAZIO_"+Path(name).name)
    return merged


def verify_ui(chat,css):
    jsx=chat.decode("utf-8")
    sheet=css.decode("utf-8")
    if (jsx.count(UI_MARKER)!=1 or jsx.count('className="knowledgeChatComposer"')!=1
            or jsx.count('id="knowledge-chat-input"')!=1
            or jsx.index('className="knowledgeChatHistory"')>
               jsx.index('className="knowledgeChatComposer"')
            or 'ref={inputRef}' not in jsx
            or 'answerCache.current.get(key)' not in jsx
            or UI_MARKER not in sheet):
        raise RuntimeError("COMPOSITOR_FINAL_INCOMPLETO")
    with tempfile.TemporaryDirectory(prefix="seppe-knowledge-build-") as folder:
        folder=Path(folder)
        src=folder/"KnowledgeChat.jsx"
        cssfile=folder/"knowledge-workspace.css"
        src.write_bytes(chat)
        cssfile.write_bytes(css)
        scripts=[
            ["node","-e",
             "const e=require('esbuild'),f=require('fs');e.transformSync(f.readFileSync(process.argv[1],'utf8'),{loader:'jsx',format:'esm'});",str(src)],
            ["node","-e",
             "const p=require('postcss'),f=require('fs');p.parse(f.readFileSync(process.argv[1],'utf8'));",str(cssfile)]
        ]
        for args in scripts:
            result=call(args,cwd=ROOT/"web/bi_factory",timeout=25)
            if result.returncode!=0:
                raise RuntimeError("SINTAXE_UI_INVALIDA")


def func_range(source,name):
    tree=ast.parse(source)
    funcs=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name==name]
    if len(funcs)!=1:raise RuntimeError("FUNCAO_OLLAMA_DESCONHECIDA")
    fn=funcs[0]
    lines=source.splitlines(keepends=True)
    return sum(map(len,lines[:fn.lineno-1])),sum(map(len,lines[:fn.end_lineno]))


def keep_warm(source):
    # A alteração não toca em num_ctx, num_predict, prompt, recuperação,
    # fontes nem verificação de JSON.
    if KEEP_WARM_MARKER in source:
        return source
    a,z=func_range(source,"interpret_for_model")
    fragment=source[a:z]
    if "# BI_FACTORY_RAG_FULL_QUESTION_V1" not in fragment:
        raise RuntimeError("PERFIL_COMPACTO_2_NAO_IDENTIFICADO")
    needle='    body=json.dumps({"model":model,"stream":False,"format":"json","think":False,'
    if fragment.count(needle)!=1 or '"keep_alive"' in fragment:
        raise RuntimeError("CHAMADA_MODELO_LOCAL_DESCONHECIDA")
    patched=fragment.replace(needle,
        '    # '+KEEP_WARM_MARKER+'\n'
        '    body=json.dumps({"model":model,"stream":False,"format":"json","think":False,"keep_alive":"10m",',1)
    result=source[:a]+patched+source[z:]
    compile(result,LIB,"exec")
    if result[:a]!=source[:a] or result[a+len(patched):]!=source[z:]:
        raise RuntimeError("PATCH_SAIU_DA_FUNCAO")
    return result


def processes():
    pids=[]
    for item in Path("/proc").iterdir():
        if not item.name.isdigit():continue
        try:
            cmd=(item/"cmdline").read_bytes().replace(b"\0",b" ").decode("utf-8","replace")
            if "scripts/serve_bi_factory_api.py" in cmd and (item/"cwd").resolve()==ROOT:
                pids.append(int(item.name))
        except (OSError,ValueError):
            continue
    return pids


def http_ok(port,path):
    try:
        with urlopen(f"http://127.0.0.1:{port}{path}",timeout=6) as r:
            return r.status==200
    except OSError:
        return False


def restart_api(pid):
    if not STARTER.is_file() or STARTER.is_symlink():
        raise RuntimeError("STARTER_LOCAL_INSEGURO")
    if pid is not None:
        if processes()!=[pid]:raise RuntimeError("API_MUDOU_ANTES_DO_REINICIO")
        os.kill(pid,signal.SIGTERM)
        for i in range(75):
            if pid not in processes():break
            time.sleep(.2)
        else:raise RuntimeError("API_NAO_ENCERROU")
    state=call(["bash",str(STARTER)],timeout=90)
    if state.returncode!=0:raise RuntimeError("REINICIO_DOS_SERVICOS_FALHOU")
    if not(http_ok(8505,"/api/overview") and http_ok(8506,"/")):
        raise RuntimeError("SERVICOS_NAO_RESPONDEM")


def write_atomic(path,data,mode):
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".seppe-followup-",delete=False) as out:
        tmp=Path(out.name)
        out.write(data)
        out.flush()
        os.fsync(out.fileno())
    try:
        os.chmod(tmp,mode)
        os.replace(tmp,path)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    print("CONHECIMENTO_CAMPO_APOS_RESPOSTA_E_DESEMPENHO",flush=True)
    if not (ROOT/".git").is_dir():
        raise RuntimeError("CHECKOUT_DESCONHECIDO")
    branch=call(["git","branch","--show-current"])
    if branch.returncode!=0 or branch.stdout.decode().strip()!=BRANCH:
        raise RuntimeError("BRANCH_LOCAL_DIVERGENTE")
    if not (http_ok(8505,"/api/overview") and http_ok(8506,"/")):
        raise RuntimeError("API_OU_INTERFACE_INDISPONIVEL")
    ps=processes()
    if len(ps)!=1:raise RuntimeError("PROCESSOS_API_DIVERGENTES")
    initial_pid=ps[0]
    paths={name:secure_local(name) for name in (CHAT,CSS,LIB)}
    originals={name:paths[name].read_bytes() for name in paths}
    modes={name:stat.S_IMODE(paths[name].stat().st_mode) for name in paths}
    updated={}
    for name in (CHAT,CSS):
        updated[name]=merge_ui(name,originals[name],git_blob(BASE_BLOBS[name]),remote(name))
    verify_ui(updated[CHAT],updated[CSS])
    updated[LIB]=keep_warm(originals[LIB].decode("utf-8")).encode("utf-8")
    changed=[name for name in (CHAT,CSS,LIB) if updated[name]!=originals[name]]
    if not changed:
        print("CONHECIMENTO_UX_JA_APLICADO",flush=True)
        return 0
    for name in paths:
        if paths[name].read_bytes()!=originals[name]:
            raise RuntimeError("ARQUIVOS_MUDARAM_DURANTE_PREPARACAO")
    if processes()!=[initial_pid]:
        raise RuntimeError("API_MUDOU_DURANTE_PREPARACAO")
    backup=BACKUP_ROOT/("knowledge-followup-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
                        +"-"+hashlib.sha256(originals[CHAT]).hexdigest()[:8])
    backup.mkdir(parents=True,exist_ok=False,mode=0o700)
    manifest={"state":"prepared","files":{}}
    for name in changed:
        dest=backup/"original"/name
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(originals[name])
        manifest["files"][name]={
            "original_sha256":hashlib.sha256(originals[name]).hexdigest(),
            "new_sha256":hashlib.sha256(updated[name]).hexdigest()}
    (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
    written=[]
    try:
        for name in (CSS,CHAT,LIB):
            if name not in changed:continue
            if paths[name].read_bytes()!=originals[name]:
                raise RuntimeError("ARQUIVO_MUDOU_ANTES_DA_GRAVACAO")
            write_atomic(paths[name],updated[name],modes[name])
            written.append(name)
        if LIB in changed:
            restart_api(initial_pid)
        if not (http_ok(8505,"/api/overview") and http_ok(8506,"/")):
            raise RuntimeError("APLICACAO_INDISPONIVEL")
        manifest["state"]="verified"
        (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
        print("CONHECIMENTO_UX_APLICADO | API_8505=OK | REACT_8506=OK",flush=True)
        print("CAMPO=APOS_ULTIMA_RESPOSTA | CACHE_CONVERSA=ATIVO | MODELO_10MIN=ATIVO",flush=True)
        print("BACKUP="+str(backup.relative_to(ROOT)),flush=True)
        return 0
    except BaseException:
        for name in reversed(written):
            if paths[name].read_bytes()==updated[name]:
                write_atomic(paths[name],originals[name],modes[name])
        manifest["state"]="rolled_back"
        (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
        try:
            live=processes()
            if LIB in written:
                if len(live)==1:
                    restart_api(live[0])
                elif not live:
                    restart_api(None)
        except Exception:
            print("AVISO: conferir saúde da API após rollback",flush=True)
        raise


if __name__=="__main__":
    try:raise SystemExit(main())
    except (OSError,ValueError,RuntimeError,UnicodeError,subprocess.SubprocessError) as exc:
        print("BLOCKED: "+str(exc).splitlines()[0][:170],flush=True)
        raise SystemExit(2)
