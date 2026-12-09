#!/usr/bin/env python3
"""Instalador explícito da consulta rápida; não é uma ação da ponte de Issues.

Executar somente pelo operador no Codespaces. Preserva personalizações por merge de três vias; para conflito na memória,
acrescenta uma rota documental isolada e preserva o interpretador local.
"""
from __future__ import annotations
import argparse
import ast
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
from urllib.request import Request, build_opener, ProxyHandler

ROOT=Path("/workspaces/bi-factory-seppe")
BASE="606be8d886a2c507b83d59fbd14d536c19ffd5c3"
APPROVED="d03b07e5f693d68926fb1b66ae9dff0b15641d5c"
TARGETS=("scripts/bi_knowledge_memory.py","web/bi_factory/src/KnowledgeChat.jsx")
SEMANTICS="scripts/bi_business_semantics.py"
TEST="scripts/test_knowledge_memory.py"
HELPER="scripts/bi_factory_local_candidate.py"
API="scripts/serve_bi_factory_api.py"
OPENER=build_opener(ProxyHandler({}))

def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT,timeout=90,stderr=subprocess.DEVNULL)

def remote(path,ref):
    if path not in (*TARGETS,SEMANTICS,TEST,HELPER) or ref not in (BASE,APPROVED):
        raise RuntimeError("REF_OU_CAMINHO_NAO_AUTORIZADO")
    return git("show",ref+":"+path)

def local(path):
    p=ROOT/path
    if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(ROOT.resolve()):
        raise RuntimeError("CAMINHO_LOCAL_INSEGURO_"+Path(path).name)
    if p.stat().st_size>3000000:
        raise RuntimeError("ARQUIVO_LOCAL_EXCESSIVO")
    return p.read_bytes()

def digest(data):
    return hashlib.sha256(data).hexdigest()

def merge_bytes(local_code,base,approved):
    if local_code==approved:return local_code
    if local_code==base:return approved
    with tempfile.TemporaryDirectory(prefix="bi-merge-") as d:
        paths=[Path(d)/x for x in ("local","base","approved")]
        for p,b in zip(paths,(local_code,base,approved)):p.write_bytes(b)
        r=subprocess.run(["git","merge-file","-p",*map(str,paths)],capture_output=True,timeout=15)
        if r.returncode!=0:
            raise RuntimeError("CONFLITO_DE_CODIGO_LOCAL")
        return r.stdout

def adapt_memory(local_code, approved):
    """Keep the installed interpret path byte-for-byte; add only explicit documentary dispatch."""
    marker=b"# BI_QUICK_DOCUMENTARY_COMPAT_V2"
    if marker in local_code:
        return local_code
    text=local_code.decode("utf-8")
    tree=ast.parse(text)
    funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="ask_question"]
    if len(funcs)!=1 or [a.arg for a in funcs[0].args.args]!=["payload"]:
        raise RuntimeError("MEMORIA_LOCAL_ASSINATURA_DESCONHECIDA")
    source=approved.decode("utf-8")
    nodes=[n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=="ask_question"]
    if len(nodes)!=1:raise RuntimeError("MEMORIA_APROVADA_INVALIDA")
    fn=nodes[0]
    stop_nodes=[n for n in fn.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=="generated" for t in n.targets)]
    if len(stop_nodes)!=1:raise RuntimeError("ANCORA_DOCUMENTAL_AUSENTE")
    body="\n".join(source.splitlines()[fn.lineno-1:stop_nodes[0].lineno-1])
    body=body.replace("def ask_question(payload):","def _bi_quick_documentary_ask(payload):",1)
    if 'if mode=="documentary":' not in body or "interpret_for_model(" in body:
        raise RuntimeError("CONTRATO_DOCUMENTAL_INSEGURO")
    if any(isinstance(n,ast.FunctionDef) and n.name=="_bi_quick_documentary_ask" for n in tree.body):
        raise RuntimeError("NOME_DOCUMENTAL_OCUPADO")
    appended=(
        "\n\n# BI_QUICK_DOCUMENTARY_COMPAT_V2\n"
        "import bi_business_semantics as business_semantics\n"+body+"\n"
        "    raise ValueError('Modo documental inválido')\n\n"
        "_bi_quick_previous_ask = ask_question\n"
        "def ask_question(payload):\n"
        "    if not isinstance(payload,dict):\n"
        "        return _bi_quick_previous_ask(payload)\n"
        "    mode=payload.get('mode','interpret')\n"
        "    if mode not in ('documentary','interpret'):\n"
        "        raise ValueError('Modo de consulta inválido')\n"
        "    if mode=='documentary':\n"
        "        return _bi_quick_documentary_ask(payload)\n"
        "    return _bi_quick_previous_ask(payload)\n"
    )
    result=local_code+appended.encode("utf-8")
    ast.parse(result.decode("utf-8"))
    return result

def adapt_context(local_code):
    """Add missing semantic metadata, retaining local retrieval and evidence."""
    marker=b"# BI_QUICK_CONTEXT_COMPAT_V4"
    if marker in local_code:return local_code
    tree=ast.parse(local_code.decode("utf-8"))
    funcs=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=="resolve_context"]
    if len(funcs)!=1 or [a.arg for a in funcs[0].args.args]!=["payload"]:
        raise RuntimeError("CONTEXTO_LOCAL_ASSINATURA_DESCONHECIDA")
    extension=b"""\
\n\n# BI_QUICK_CONTEXT_COMPAT_V4
import bi_business_semantics as _bi_quick_semantics
_bi_quick_previous_context = resolve_context
def resolve_context(payload):
    original = _bi_quick_previous_context(payload)
    if not isinstance(original, dict) or not isinstance(original.get("terms"), list):
        raise ValueError("Formato local do contexto desconhecido")
    result = dict(original)
    rows = []
    for row in original["terms"]:
        if not isinstance(row,dict) or not isinstance(row.get("field"),str):
            raise ValueError("Campo do contexto local desconhecido")
        item = dict(row)
        if "semantic_suggestion" not in item:
            item["semantic_suggestion"] = _bi_quick_semantics.classify_field(item["field"])
        if "business_concept" not in item:
            item["business_concept"] = _bi_quick_semantics.get_approved(payload["project_id"],item["semantic_suggestion"].get("concept"))
        rows.append(item)
    result["terms"] = rows
    result["review_required"] = True
    return result
"""
    result=local_code+extension
    ast.parse(result.decode("utf-8"))
    return result

def optional_semantics():
    path=ROOT/SEMANTICS
    if path.is_symlink():raise RuntimeError("MODULO_SEMANTICO_LINK_INSEGURO")
    if path.exists():
        code=local(SEMANTICS)
        names={n.name for n in ast.parse(code.decode("utf-8")).body if isinstance(n,ast.FunctionDef)}
        if not {"classify_field","get_approved"}<=names:
            raise RuntimeError("MODULO_SEMANTICO_LOCAL_INCOMPATIVEL")
        return code,code
    return None,remote(SEMANTICS,APPROVED)


def adapt_chat(local_code, approved):
    """Preserve the local chat and expose approved documentary chat alongside it."""
    marker=b"// BI_QUICK_CHAT_COMPAT_V3"
    if marker in local_code:
        return local_code
    text=local_code.decode("utf-8")
    # Recognize only the known component export; no removal of local functions.
    if any(x in text for x in ("BIQuickReact", "BIQuickDocumentaryComponent", "BIQuickChatCompat")):
        raise RuntimeError("NOME_COMPONENTE_COMPAT_OCUPADO")
    declaration=r"(?m)^export\s+default\s+(function\s+KnowledgeChat\s*\()"
    expression=r"(?m)^export\s+default\s+KnowledgeChat\s*;?\s*$"
    if len(re.findall(declaration,text))==1:
        preserved=re.sub(declaration,r"\1",text,count=1)
    elif len(re.findall(expression,text))==1:
        preserved=re.sub(expression,"// Exportação encaminhada pelo seletor de consulta",text,count=1)
    else:
        raise RuntimeError("EXPORT_KNOWLEDGECHAT_LOCAL_NAO_RECONHECIDO")
    if re.search(r"\bexport\s+default\b",preserved):
        raise RuntimeError("EXPORT_KNOWLEDGECHAT_AMBIGUO")
    quick=approved.decode("utf-8")
    header='import React,{useEffect,useRef,useState} from "react";'
    if not quick.startswith(header) or quick.count("export default function KnowledgeChat(")!=1:
        raise RuntimeError("CHAT_APROVADO_NAO_RECONHECIDO")
    quick=quick[len(header):].replace("export default function KnowledgeChat(","function QuickChat(",1)
    mode=' const [mode,setMode]=useState("documentary");'
    if quick.count(mode)!=1:
        raise RuntimeError("MODO_DOCUMENTAL_APROVADO_AUSENTE")
    quick=quick.replace(mode,' const mode="documentary";',1)
    selector=r'(?s)   <label htmlFor="knowledge-chat-mode">.*?</select>\n'
    if len(re.findall(selector,quick))!=1:
        raise RuntimeError("SELETOR_APROVADO_NAO_RECONHECIDO")
    quick=re.sub(selector,"",quick,count=1)
    if "setMode(" in quick:
        raise RuntimeError("SELETOR_RESIDUAL")
    wrapper=(
        '\n\n// BI_QUICK_CHAT_COMPAT_V3\n'
        'import * as BIQuickReact from "react";\n'
        'const BIQuickDocumentaryComponent=(()=>{\n'
        ' const React=BIQuickReact;\n'
        ' const {useEffect,useRef,useState}=BIQuickReact;\n'
        +quick+'\n return QuickChat;\n})();\n'
        'export default function BIQuickChatCompat(props){\n'
        ' const [mode,setMode]=BIQuickReact.useState("documentary");\n'
        ' return <>\n'
        '  <div className="knowledgeChatHead" style={{padding:"8px 12px",display:"flex",gap:12,alignItems:"center",flexWrap:"wrap"}}>\n'
        '   <label htmlFor="bi-quick-mode">Modo de consulta</label>\n'
        '   <select id="bi-quick-mode" value={mode} onChange={e=>setMode(e.target.value)}>\n'
        '    <option value="documentary">Consulta rápida — sem IA</option>\n'
        '    <option value="interpret">Interpretação pela IA local — experimental</option>\n'
        '   </select>\n'
        '   <small>Ao trocar o modo, inicia-se uma nova conversa.</small>\n'
        '  </div>\n'
        '  {mode==="documentary"?<BIQuickDocumentaryComponent {...props}/>:<KnowledgeChat {...props}/>}\n'
        ' </>;\n}\n'
    )
    return (preserved+wrapper).encode("utf-8")


def prepare_target(name, local_code, base, approved):
    try:
        return merge_bytes(local_code,base,approved)
    except RuntimeError as e:
        if str(e)!="CONFLITO_DE_CODIGO_LOCAL":raise
        if name==TARGETS[0]:
            print("CONCILIACAO_PONTUAL_MEMORIA | interpretador local preservado",flush=True)
            return adapt_context(adapt_memory(local_code,approved))
        if name==TARGETS[1]:
            print("CONCILIACAO_PONTUAL_CHAT | interface local preservada",flush=True)
            return adapt_chat(local_code,approved)
        raise RuntimeError("CONFLITO_DE_CODIGO_LOCAL_"+Path(name).name) from e


def atomic(path,data,mode):
    with tempfile.NamedTemporaryFile(dir=path.parent,prefix=".bi-quick-",delete=False) as f:
        temp=Path(f.name);f.write(data);f.flush();os.fsync(f.fileno())
    try:
        os.chmod(temp,mode);os.replace(temp,path)
    finally:temp.unlink(missing_ok=True)

def request(port,path,body=None,timeout=6):
    data=None if body is None else json.dumps(body).encode()
    r=Request("http://127.0.0.1:"+str(port)+path,data=data,headers={"Content-Type":"application/json"})
    with OPENER.open(r,timeout=timeout) as res:
        if res.status!=200:raise RuntimeError("HTTP_INESPERADO")
        raw=res.read(8_000_001)
        if len(raw)>8_000_000:raise RuntimeError("RESPOSTA_EXCESSIVA")
        return raw

def health():
    request(8505,"/api/overview")
    request(8506,"/")
    request(8506,"/visual-editor/official-8507/index.html")

def api_processes():
    found=[]
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():continue
        try:
            if p.stat().st_uid!=os.getuid() or (p/"cwd").resolve()!=ROOT:continue
            a=(p/"cmdline").read_bytes().rstrip(b"\0").split(b"\0")
            if len(a)<2:continue
            index=2 if a[1]==b"-u" else 1
            if len(a)<=index or Path(os.fsdecode(a[index])).name!=Path(API).name:continue
            script=Path(os.fsdecode(a[index]))
            if not script.is_absolute():script=ROOT/script
            if script.resolve()!=ROOT/API:continue
            if not re.fullmatch(r"python(?:3(?:\.\d+)?)?",Path(os.fsdecode(a[0])).name):continue
            found.append(int(p.name))
        except (OSError,ValueError):continue
    return sorted(found)

def capture_process():
    pids=api_processes()
    if len(pids)!=1:raise RuntimeError("PROCESSO_API_AUSENTE_OU_AMBIGUO")
    pid=pids[0];p=Path("/proc")/str(pid)
    argv=[os.fsdecode(x) for x in (p/"cmdline").read_bytes().rstrip(b"\0").split(b"\0")]
    index=2 if argv[1]=="-u" else 1
    if argv[index+1:] not in (["--port","8505"],["--port=8505"],[]):
        raise RuntimeError("ARGUMENTOS_API_NAO_RECONHECIDOS")
    exe=(p/"exe").resolve()
    if not re.fullmatch(r"python(?:3(?:\.\d+)?)?",exe.name):
        raise RuntimeError("EXECUTAVEL_API_NAO_RECONHECIDO")
    # Reutilizar o ambiente do próprio processo, sem imprimir nem persistir
    # credenciais; preserva configurações locais, incluindo o Ollama.
    env={}
    for entry in (p/"environ").read_bytes().split(b"\0"):
        if b"=" in entry:
            k,v=entry.split(b"=",1);env[os.fsdecode(k)]=os.fsdecode(v)
    listeners=subprocess.check_output(["ss","-H","-ltnp","sport","=",":8505"],text=True,timeout=5)
    if not re.search(r"\bpid="+str(pid)+r"\b",listeners):
        raise RuntimeError("PROCESSO_NAO_CONFIRMADO_NA_PORTA_8505")
    start=(p/"stat").read_text().rsplit(")",1)[1].split()[19]
    return pid,argv,exe,env,start

def stop(pid,expected_start):
    if api_processes()!=[pid]:
        raise RuntimeError("PROCESSO_API_MUDOU")
    start=(Path("/proc")/str(pid)/"stat").read_text().rsplit(")",1)[1].split()[19]
    if start!=expected_start:raise RuntimeError("PID_REUTILIZADO")
    os.kill(pid,signal.SIGTERM)
    for _ in range(80):
        if pid not in api_processes():return
        time.sleep(.25)
    raise RuntimeError("API_NAO_ENCERROU")

def start_api(config,log):
    _,argv,exe,env,_=config
    fd=os.open(log,os.O_WRONLY|os.O_CREAT|os.O_APPEND,0o600)
    with os.fdopen(fd,"ab") as out:
        proc=subprocess.Popen(argv,executable=str(exe),cwd=ROOT,env=env,
              stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,start_new_session=True)
    for _ in range(40):
        if proc.poll() is not None:raise RuntimeError("API_NOVA_ENCERROU")
        try:
            if api_processes()==[proc.pid]:
                health()
                return proc.pid
        except (OSError,RuntimeError):pass
        time.sleep(.5)
    raise RuntimeError("API_NOVA_NAO_RESPONDEU")

def smoke():
    projects=json.loads(request(8505,"/api/projects")).get("projects")
    if not isinstance(projects,list):raise RuntimeError("LISTA_PROJETOS_INVALIDA")
    ids=[x.get("id") for x in projects if isinstance(x,dict)]
    ids=[x for x in ids if isinstance(x,str) and re.fullmatch(r"[A-Za-z0-9_-]{1,120}",x)]
    if not ids:raise RuntimeError("SEM_PROJETO_PARA_VALIDAR")
    selected=None
    for pid in ids:
        status=json.loads(request(8505,"/api/projects/"+pid+"/knowledge-memory"))
        if status.get("indexed_documents",0)>0:
            selected=pid;break
    pid=selected or ids[0]
    started=time.monotonic()
    result=json.loads(request(8506,"/api/projects/"+pid+"/ask-knowledge",
                       {"project_id":pid,"question":"O que é CAPAG?","mode":"documentary"},timeout=15))
    if result.get("project_id")!=pid or result.get("mode")!="documentary" or result.get("ai_enabled") is not False:
        raise RuntimeError("CONTRATO_CONSULTA_RAPIDA_INVALIDO")
    kind=result.get("answer_type")
    if kind not in ("excerpt","approved_concept","not_found","not_indexed"):
        raise RuntimeError("TIPO_RESPOSTA_INVALIDO")
    if kind in ("excerpt","approved_concept") and not result.get("evidence"):
        raise RuntimeError("EVIDENCIA_AUSENTE")
    # Nunca publicar conteúdo de fonte ou identificador de projeto.
    print("CONSULTA_RAPIDA_HTTP=OK | tipo="+kind+" | segundos="+str(round(time.monotonic()-started,2)),flush=True)
    if kind in ("not_found","not_indexed"):
        print("FONTE_REAL_CAPAG_NAO_COMPROVADA",flush=True)

def self_test():
    base=b"one\nsame\nthree\nfour\nfive\nsix\nseven\n"
    approved=base.replace(b"one",b"new")
    customized=base.replace(b"seven",b"custom")
    assert merge_bytes(customized,base,approved)==approved.replace(b"seven",b"custom")
    assert merge_bytes(approved,base,approved)==approved
    try:merge_bytes(base.replace(b"one",b"other"),base,approved)
    except RuntimeError:pass
    else:raise AssertionError("merge conflitante aceito")
    print("SELF_TEST_MERGE=OK",flush=True)
    root=Path(__file__).resolve().parents[1]
    if (root/TARGETS[0]).is_file():
        approved=(root/TARGETS[0]).read_bytes()
        previous=b"def ask_question(payload):\n    return {'preserved': True}\n"
        candidate=adapt_memory(previous,approved)
        assert candidate.startswith(previous)
        assert adapt_memory(candidate,approved)==candidate
        ns={};exec(compile(candidate,"synthetic","exec"),ns)
        assert ns["ask_question"]({})=={"preserved":True}
        try:ns["ask_question"]({"mode":"invalid"})
        except ValueError:pass
        else:raise AssertionError("modo inválido aceito")
        print("SELF_TEST_COMPATIBILIDADE_MEMORIA=OK",flush=True)
        ui=(root/TARGETS[1]).read_bytes()
        previous_ui=b"import React from 'react';\nexport default function KnowledgeChat(props){return <div>LOCAL_CUSTOM</div>;}\n"
        candidate_ui=adapt_chat(previous_ui,ui)
        assert b"function KnowledgeChat(props){return <div>LOCAL_CUSTOM</div>;}" in candidate_ui
        assert b"<KnowledgeChat {...props}/>" in candidate_ui
        assert candidate_ui.count(b"export default")==1
        assert adapt_chat(candidate_ui,ui)==candidate_ui
        print("SELF_TEST_COMPATIBILIDADE_CHAT=OK",flush=True)

def install():
    if git("branch","--show-current").decode().strip()!="teste/cadastro-filtros-20261113":
        raise RuntimeError("BRANCH_LOCAL_NAO_AUTORIZADA")
    origin=git("remote","get-url","origin").decode().strip().removesuffix(".git")
    if origin not in ("https://github.com/edineilemes-source/bi-factory-seppe",
                      "git@github.com:edineilemes-source/bi-factory-seppe",
                      "ssh://git@github.com/edineilemes-source/bi-factory-seppe"):
        raise RuntimeError("ORIGIN_NAO_AUTORIZADO")
    health()
    config=capture_process()
    old={n:local(n) for n in TARGETS}
    modes={n:stat.S_IMODE((ROOT/n).stat().st_mode) for n in TARGETS}
    proposal={n:prepare_target(n,old[n],remote(n,BASE),remote(n,APPROVED)) for n in TARGETS}
    previous_semantics,new_semantics=optional_semantics()
    if previous_semantics is None:
        old[SEMANTICS]=None;proposal[SEMANTICS]=new_semantics;modes[SEMANTICS]=0o644
        print("MODULO_SEMANTICO_APROVADO | adicao sem substituir arquivo existente",flush=True)
    targets=tuple(proposal)
    def current(n):
        p=ROOT/n
        if n==SEMANTICS and not p.exists() and not p.is_symlink():return None
        return local(n)
    ast.parse(proposal[TARGETS[0]].decode())
    if b'mode=="documentary"' not in proposal[TARGETS[0]] or b'Consulta r' not in proposal[TARGETS[1]]:
        raise RuntimeError("CANDIDATO_SEM_MODO_DOCUMENTAL")
    if b"ask-knowledge" not in local(API):raise RuntimeError("ROTA_API_AUSENTE")
    with tempfile.TemporaryDirectory(prefix="bi-quick-candidate-") as tmp:
        directory=Path(tmp);helper=directory/"helper.py";helper.write_bytes(remote(HELPER,APPROVED))
        spec=importlib.util.spec_from_file_location("bi_quick_helper",helper)
        m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        candidate=directory/"snapshot";candidate.mkdir();m.copy_local(ROOT,candidate)
        for n,b in proposal.items():(candidate/n).write_bytes(b)
        (candidate/TEST).write_bytes(remote(TEST,APPROVED))
        # Teste sintético nunca aponta para a base operacional.
        env={k:os.environ[k] for k in ("PATH","LANG","LC_ALL","TMPDIR") if k in os.environ}
        env["HOME"]=str(directory);env["BI_KNOWLEDGE_OLLAMA_MODEL"]=""
        subprocess.run([sys.executable,TEST],cwd=candidate,env=env,check=True,timeout=120)
        m.run_static_checks(candidate,directory/"build.log")
    print("CANDIDATO_LOCAL_TESTES_E_BUILD=OK",flush=True)
    if all(old[n]==proposal[n] for n in targets):
        smoke();print("JA_INSTALADO",flush=True);return
    if capture_process()[0]!=config[0] or any(current(n)!=old[n] for n in targets):
        raise RuntimeError("ESTADO_LOCAL_MUDOU")
    backup=ROOT/".git/bi-factory-bridge-v2/backups"/("knowledge-quick-"+str(time.time_ns()))
    backup.mkdir(parents=True,exist_ok=False,mode=0o700)
    manifest={"state":"prepared","approved_sha":APPROVED,"files":{}}
    for n in targets:
        if old[n] is not None:
            dest=backup/"original"/n;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(old[n])
        manifest["files"][n]={"old_sha256":digest(old[n]) if old[n] is not None else None,"new_sha256":digest(proposal[n]),"existed":old[n] is not None}
    def save():
        atomic(backup/"manifest.json",json.dumps(manifest,indent=2).encode(),0o600)
    save();written=[];stopped=False
    try:
        for n in targets:
            if current(n)!=old[n]:raise RuntimeError("ARQUIVO_MUDOU_ANTES_DA_GRAVACAO")
            if proposal[n]!=old[n]:
                atomic(ROOT/n,proposal[n],modes[n]);written.append(n)
        stop(config[0],config[4]);stopped=True
        start_api(config,backup/"api.log")
        request(8506,"/src/KnowledgeChat.jsx")
        smoke()
        manifest["state"]="verified";save()
        print("CONSULTA_RAPIDA_INSTALADA | API_8505=OK | UI_8506=OK | BACKUP="+str(backup.relative_to(ROOT)),flush=True)
    except BaseException:
        conflict=False
        for n in reversed(written):
            if current(n)==proposal[n]:
                if old[n] is None:(ROOT/n).unlink()
                else:atomic(ROOT/n,old[n],modes[n])
            else:conflict=True
        manifest["state"]="rollback_concurrent_change" if conflict else "rollback";save()
        try:
            if stopped and not conflict:
                pids=api_processes()
                if len(pids)==1:
                    current=capture_process();stop(current[0],current[4])
                elif pids:raise RuntimeError("API_AMBIGUA")
                start_api(config,backup/"rollback-api.log")
                print("ROLLBACK_API=OK",flush=True)
        except Exception:print("AVISO: verificar serviço 8505 após rollback",flush=True)
        raise

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    try:
        if a.self_test:self_test()
        else:install()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        print("BLOCKED: "+type(e).__name__+" "+str(e).splitlines()[0][:140],flush=True)
        raise SystemExit(2)
