#!/usr/bin/env python3
"""Install the experimental AI into the existing BI Factory, preserving local code."""
from __future__ import annotations
import ast
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time
from urllib.request import build_opener, ProxyHandler

ROOT=Path("/workspaces/bi-factory-seppe")
SUPPORT="7205b642d407b16f5acd0849aa35beede266a02e"
REF="refs/bi-intelligence-application/candidate"
MODULES=tuple("scripts/"+n+".py" for n in (
    "bi_intelligence_lab","bi_intelligence_v2","bi_intelligence_v3","bi_intelligence_v4",
    "bi_intelligence_v6","bi_intelligence_v7","bi_intelligence_application"))
NEW=MODULES+("web/bi_factory/src/IntelligenceLocal.jsx",)
API="scripts/serve_bi_factory_api.py"
CHAT="web/bi_factory/src/KnowledgeChat.jsx"
MODEL="qwen3:4b"
EXPECTED="359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7"

def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT,timeout=120,stderr=subprocess.DEVNULL)

def bytes_at(ref,path):
    return git("show",ref+":"+path)

def load_module(path,name):
    spec=importlib.util.spec_from_file_location(name,path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod

def patch_api(raw):
    marker="# BI_INTELLIGENCE_APPLICATION_V1"
    text=raw.decode("utf-8")
    if marker in text:return raw
    tree=ast.parse(text)
    funcs=[n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=="_projects_dispatch"]
    if len(funcs)!=1:raise RuntimeError("DESPACHO_LOCAL_NAO_RECONHECIDO")
    fn=funcs[0]
    if [a.arg for a in fn.args.args]!=["self","method"]:raise RuntimeError("ASSINATURA_API_INCOMPATIVEL")
    first=fn.body[0]
    if isinstance(first,ast.Expr) and isinstance(first.value,ast.Constant) and isinstance(first.value.value,str):
        if len(fn.body)<2:raise RuntimeError("DESPACHO_VAZIO")
        first=fn.body[1]
    lines=text.splitlines(keepends=True)
    indent=" "*first.col_offset
    insert="".join(indent+x+"\n" for x in (
        marker,"import bi_intelligence_application",
        "if bi_intelligence_application.dispatch(self, method):",
        "    return True"))
    lines.insert(first.lineno-1,insert)
    result="".join(lines)
    ast.parse(result)
    return result.encode()

def patch_chat(raw):
    text=raw.decode("utf-8")
    if "// BI_INTELLIGENCE_APPLICATION_V1" in text:return raw
    marker="// BI_QUICK_CHAT_COMPAT_V3"
    if marker not in text:raise RuntimeError("CHAT_COMPATIBILIDADE_NAO_INSTALADO")
    start=text.index(marker)
    prior,tail=text[:start],text[start:]
    anchor='export default function BIQuickChatCompat(props){\n const [mode,setMode]=BIQuickReact.useState("documentary");'
    if tail.count(anchor)!=1:raise RuntimeError("SELETOR_LOCAL_NAO_RECONHECIDO")
    tail=tail.replace(anchor,'export default function BIQuickChatCompat(props){\n const [mode,setMode]=BIQuickReact.useState("intelligence");',1)
    anchor='    <option value="documentary">Consulta rápida — sem IA</option>'
    if tail.count(anchor)!=1:raise RuntimeError("OPCAO_LOCAL_NAO_RECONHECIDA")
    tail=tail.replace(anchor,'    <option value="intelligence">Nova inteligência local — Qwen3 4B</option>\n'+anchor,1)
    anchor='{mode==="documentary"?<BIQuickDocumentaryComponent {...props}/>:<KnowledgeChat {...props}/>}';
    if tail.count(anchor)!=1:raise RuntimeError("MOUNT_LOCAL_NAO_RECONHECIDO")
    tail=tail.replace(anchor,'{mode==="intelligence"?<IntelligenceLocal key={props.projectId} {...props}/>:mode==="documentary"?<BIQuickDocumentaryComponent {...props}/>:<KnowledgeChat {...props}/>}',1)
    return ('// BI_INTELLIGENCE_APPLICATION_V1\nimport IntelligenceLocal from "./IntelligenceLocal";\n'+prior+tail).encode()

def identity():
    opener=build_opener(ProxyHandler({}))
    with opener.open("http://127.0.0.1:11434/api/tags",timeout=10) as response:
        tags=json.loads(response.read(2_000_000))
    found=next((m for m in tags.get("models",[]) if m.get("name")==MODEL or m.get("model")==MODEL),None)
    if found and (found.get("remote_host") or found.get("remote_model")):raise RuntimeError("MODELO_NAO_LOCAL")
    return found

def ensure_model():
    found=identity()
    if not found:
        cli=shutil.which("ollama")
        if not cli:raise RuntimeError("OLLAMA_CLI_AUSENTE")
        print("BAIXANDO_MODELO_LOCAL_QWEN3_4B",flush=True)
        env=dict(os.environ);env["OLLAMA_HOST"]="127.0.0.1:11434";env["OLLAMA_NO_CLOUD"]="1"
        subprocess.run([cli,"pull",MODEL],env=env,check=True,timeout=900)
        found=identity()
    if not found or not found.get("digest"):raise RuntimeError("MODELO_LOCAL_NAO_DISPONIVEL")
    observed=found["digest"].removeprefix("sha256:")
    print("MODELO_LOCAL="+MODEL+" | DIGEST="+observed,flush=True)
    if observed!=EXPECTED:
        print("AVISO: digest diferente do ensaio; modelo candidato não equivalente ao benchmark",flush=True)

def self_test():
    sample=b"class Handler:\n    def _projects_dispatch(self,method):\n        return False\n"
    patched=patch_api(sample);assert b"return False" in patched and patch_api(patched)==patched
    sample=('// BI_QUICK_CHAT_COMPAT_V3\nexport default function BIQuickChatCompat(props){\n const [mode,setMode]=BIQuickReact.useState("documentary");\n'
            '    <option value="documentary">Consulta rápida — sem IA</option>\n'
            '{mode==="documentary"?<BIQuickDocumentaryComponent {...props}/>:<KnowledgeChat {...props}/>}\n}').encode()
    patched=patch_chat(sample);assert b"IntelligenceLocal key=" in patched and patch_chat(patched)==patched
    print("SELF_TEST_INTEGRACAO=OK",flush=True)

def install():
    if git("branch","--show-current").decode().strip()!="teste/cadastro-filtros-20261113":raise RuntimeError("BRANCH_LOCAL_INCOMPATIVEL")
    origin=git("remote","get-url","origin").decode().strip().removesuffix(".git")
    if origin not in ("https://github.com/edineilemes-source/bi-factory-seppe","git@github.com:edineilemes-source/bi-factory-seppe","ssh://git@github.com/edineilemes-source/bi-factory-seppe"):raise RuntimeError("ORIGIN_INCOMPATIVEL")
    sha=git("rev-parse","--verify",REF+"^{commit}").decode().strip()
    with tempfile.TemporaryDirectory(prefix="bi-intelligence-install-") as d:
        tmp=Path(d)
        support=tmp/"support.py";support.write_bytes(bytes_at(SUPPORT,"scripts/install_knowledge_operational.py"))
        s=load_module(support,"bi_previous_installer")
        s.health();config=s.capture_process()
        old={};new={};modes={}
        for n in (*NEW,API,CHAT):
            p=ROOT/n
            if p.is_symlink() or not p.parent.resolve().is_relative_to(ROOT):raise RuntimeError("CAMINHO_INSEGURO")
            old[n]=s.local(n) if p.exists() else None
            modes[n]=(p.stat().st_mode & 0o777) if p.exists() else 0o644
            if n==API:new[n]=patch_api(old[n])
            elif n==CHAT:new[n]=patch_chat(old[n])
            else:
                new[n]=bytes_at(sha,n)
                if old[n] is not None and old[n]!=new[n]:
                    # Only update our exact previously deployed adapter; all
                    # other divergent installed modules remain protected.
                    if n!="scripts/bi_intelligence_application.py" or old[n] not in (bytes_at("74d7e3776479902db8d938db11b20d315a357da7",n),bytes_at("808fc8e25861ecde873bae960864944ac3765576",n)):
                        raise RuntimeError("ARQUIVO_LOCAL_DIVERGENTE_"+p.name)
                    print("ATUALIZANDO_ADAPTADOR_IA_INSTALADO",flush=True)
        ensure_model()
        print("RECURSOS_LOCAL | cpu_logicas="+str(len(os.sched_getaffinity(0)))+" | RAM_kB="+next((l.split()[1] for l in Path("/proc/meminfo").read_text().splitlines() if l.startswith("MemAvailable:")),"?"),flush=True)
        for key in ("cpu.max","memory.max","memory.current"):
            p=Path("/sys/fs/cgroup")/key
            if p.is_file():print("CGROUP_"+key+"="+p.read_text().strip(),flush=True)
        helper=tmp/"helper.py";helper.write_bytes(bytes_at(SUPPORT,"scripts/bi_factory_local_candidate.py"))
        h=load_module(helper,"bi_local_build")
        snap=tmp/"snapshot";snap.mkdir();h.copy_local(ROOT,snap)
        for n,b in new.items():(snap/n).write_bytes(b)
        env={k:os.environ[k] for k in ("PATH","LANG","LC_ALL","TMPDIR") if k in os.environ}
        env["HOME"]=str(tmp);env["BI_KNOWLEDGE_OLLAMA_MODEL"]=""
        test="scripts/test_knowledge_memory.py"
        (snap/test).write_bytes(bytes_at(SUPPORT,test))
        subprocess.run([sys.executable,test],cwd=snap,env=env,check=True,timeout=120)
        test="scripts/test_intelligence_application.py"
        (snap/test).write_bytes(bytes_at(sha,test))
        subprocess.run([sys.executable,test],cwd=snap,env=env,check=True,timeout=120)
        subprocess.run([sys.executable,"-m","py_compile",*MODULES,API],cwd=snap,env=env,check=True,timeout=60)
        h.run_static_checks(snap,tmp/"build.log")
        print("CANDIDATO_IA_LOCAL_TESTES_E_BUILD=OK",flush=True)
        def current(n):
            p=ROOT/n
            if not p.exists() and not p.is_symlink():return None
            return s.local(n)
        if any(current(n)!=old[n] for n in new) or s.capture_process()[0]!=config[0]:raise RuntimeError("ESTADO_LOCAL_MUDOU")
        backup=ROOT/".git/bi-factory-bridge-v2/backups"/("intelligence-app-"+str(time.time_ns()))
        backup.mkdir(parents=True,exist_ok=False,mode=0o700)
        manifest={"state":"prepared","commit":sha,"files":{}}
        for n in new:
            if old[n] is not None:
                p=backup/"original"/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(old[n])
            manifest["files"][n]={"existed":old[n] is not None,"old":hashlib.sha256(old[n]).hexdigest() if old[n] is not None else None,"new":hashlib.sha256(new[n]).hexdigest()}
        def save():s.atomic(backup/"manifest.json",json.dumps(manifest,indent=2).encode(),0o600)
        save();written=[];stopped=False
        try:
            for n in new:
                if current(n)!=old[n]:raise RuntimeError("ARQUIVO_MUDOU")
                if new[n]!=old[n]:
                    s.atomic(ROOT/n,new[n],modes[n]);written.append(n)
            s.stop(config[0],config[4]);stopped=True
            s.start_api(config,backup/"api.log")
            s.smoke()
            s.request(8506,"/src/IntelligenceLocal.jsx")
            projects=json.loads(s.request(8505,"/api/projects"))["projects"]
            pid=next((p["id"] for p in projects if p.get("id")=="pmcg-financas-publicas"),projects[0]["id"] if projects else None)
            if not pid or not re.fullmatch(r"[A-Za-z0-9_-]{1,120}",pid):raise RuntimeError("PROJETO_TESTE_AUSENTE")
            base="/api/projects/"+pid+"/intelligence-local"
            meta=json.loads(s.request(8506,base,timeout=15))
            if meta.get("model",{}).get("name")!=MODEL:raise RuntimeError("ROTA_IA_NAO_VALIDADA")
            manifest["state"]="installed_api_verified";save()
        except BaseException:
            conflict=False
            for n in reversed(written):
                if current(n)==new[n]:
                    if old[n] is None:(ROOT/n).unlink()
                    else:s.atomic(ROOT/n,old[n],modes[n])
                else:conflict=True
            manifest["state"]="rollback_concurrent_change" if conflict else "rollback";save()
            if stopped and not conflict:
                try:
                    pids=s.api_processes()
                    if len(pids)==1:
                        c=s.capture_process();s.stop(c[0],c[4])
                    elif pids:raise RuntimeError("API_AMBIGUA")
                    s.start_api(config,backup/"rollback.log")
                except Exception:print("AVISO: verificar API após rollback",flush=True)
            raise
        # Actual model invocation through the application. Semantic failure
        # is shown, not treated as approval or hidden by a retrieval fallback.
        print("INTELIGENCIA_LOCAL_INSTALADA | API_8505=OK | UI_8506=OK | BACKUP="+str(backup.relative_to(ROOT)),flush=True)
        try:
            print("TESTE_IA_REAL_CAPAG_INICIADO",flush=True)
            started=time.monotonic()
            job=json.loads(s.request(8506,base,{"project_id":pid,"action":"ask","session":"teste-instalacao","question":"O que é CAPAG e quais são seus indicadores?"},timeout=15))
            jid=job["job_id"]
            while time.monotonic()-started<240:
                result=json.loads(s.request(8506,base+"/"+jid))
                if result["status"]=="failed":
                    print("IA_REAL_FALHOU | "+str(result.get("message",""))[:180],flush=True);break
                if result["status"]=="completed":
                    r=result["result"]
                    print("IA_REAL_RESULTADO | basis="+str(r.get("basis"))+" | status="+str(r.get("status"))+" | fontes="+str(len(r.get("citations",[])))+" | segundos="+str(r.get("elapsed_seconds")),flush=True)
                    print("IA_METRICAS="+json.dumps(r.get("inference_metrics",[]),ensure_ascii=False),flush=True)
                    break
                time.sleep(2)
            else:print("IA_REAL_AINDA_PROCESSANDO | abra a interface",flush=True)
        except Exception as e:print("IA_REAL_TESTE_NAO_CONCLUIDO | "+type(e).__name__,flush=True)

if __name__=="__main__":
    try:
        if "--self-test" in sys.argv:self_test()
        else:install()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        print("BLOCKED: "+type(e).__name__+" "+str(e).splitlines()[0][:160],flush=True)
        raise SystemExit(2)
