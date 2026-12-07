#!/usr/bin/env python3
"""Instala integração em checkout existente, sem sobrescrever módulos divergentes."""
import ast
import fcntl
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import urllib.request

ROOT=Path("/workspaces/bi-factory-seppe")
SHA="b7b29f27b7f423e4497d11649157bfb687e2f26f"
PREVIOUS=("7762cc4509f7add6cda2b2023ffe5d88d2540a6d","159c1a06cecc0e5585506cfc28157e918c47b4d5","13c71ff5cb57827eaf5d714218006f8d352ad98a","56e1c3156b9e283835f385aa6ca68484ab44af0e")
UPGRADE={"scripts/bi_knowledge_integrated.py","scripts/bi_knowledge_domains.py","web/bi_factory/src/KnowledgeCompilerPanel.jsx","web/bi_factory/src/DomainWorkspace.jsx"}
BASE="web/bi_factory/src/"
API="scripts/serve_bi_factory_api.py"
WS=BASE+"KnowledgeWorkspace.jsx"
DATA=BASE+"DataWorkspace.jsx"
NEW=("scripts/bi_knowledge_compiler.py","scripts/bi_knowledge_compiler_compact.py",
     "scripts/bi_knowledge_compiler_batch.py","scripts/bi_knowledge_compiler_semantic.py",
     "scripts/bi_knowledge_modeling_focus.py","scripts/bi_knowledge_fast_scan.py","scripts/bi_knowledge_domains.py","scripts/bi_knowledge_integrated.py","scripts/bi_domain_field_semantics.py","scripts/bi_domain_conceptual_model.py","scripts/bi_domain_pipeline.py",
     BASE+"KnowledgeCompilerPanel.jsx",BASE+"DomainWorkspace.jsx",BASE+"DomainFieldReview.jsx",BASE+"DomainConceptualGraph.jsx",BASE+"DomainPipeline.jsx")

def git(*args):
    return subprocess.check_output(["git",*args],cwd=ROOT,timeout=30)
def get(name):
    return git("show",SHA+":"+name)
def replace(s,a,b):
    if b in s:return s
    if s.count(a)!=1:raise RuntimeError("ANCORA_LOCAL_NAO_UNICA: "+a[:80])
    return s.replace(a,b,1)
def patch_api(s):
    s=replace(s,"    def _projects_dispatch(self, method):\n",
        "    def _projects_dispatch(self, method):\n        # BI_COMPILER_INTEGRATED_V1\n        import bi_knowledge_integrated\n        if bi_knowledge_integrated.dispatch(self, method):\n            return True\n")
    # A âncora é restrita ao método de projetos, preservando as outras APIs.
    start=s.index("    def _projects_dispatch(self, method):")
    end=s.index("\n    def ",start+10)
    part=s[start:end]
    part=replace(part,'            self._analytics_send(result, 201 if method == "POST" else 200)',
        '            # BI_COMPILER_AUTO_DOCUMENTS_V1\n            if method == "POST" and len(parts) >= 4 and parts[3] in ("documents","auto-download","index-knowledge","approve","read-documents"):\n                bi_knowledge_integrated.notify_documents(parts[2])\n            self._analytics_send(result, 201 if method == "POST" else 200)')
    return s[:start]+part+s[end:]
def patch_ws(s):
    s=replace(s,'import "./knowledge-workspace.css";','import "./knowledge-workspace.css";\nimport {KnowledgeCompilerPanel} from "./KnowledgeCompilerPanel.jsx";')
    s=replace(s,'detail:"Fazer perguntas aos PDFs, com fonte e página. IA quando configurada."}',
        'detail:"Fazer perguntas aos PDFs, com fonte e página. IA quando configurada."},\n {id:"compilar",num:"4",heading:"Aquisição de conhecimento",detail:"Processar documentos, revisar conceitos e construir o dicionário semântico."}')
    s=s.replace("uma das três áreas","uma das áreas")
    return replace(s,' </div>;\n}', '  <section id={prefix+"-panel-compilar"} role="tabpanel" aria-labelledby={prefix+"-tab-compilar"} hidden={active!=="compilar"} className="knowledgeWorkPane">\n   {active==="compilar"&&<KnowledgeCompilerPanel key={project.id} projectId={project.id}/>}\n  </section>\n </div>;\n}')
def merge_data_text(local_text,base_text,new_text):
    """Three-way reconciliation in a temporary folder only. No checkout merge."""
    if local_text==new_text:return local_text
    with tempfile.TemporaryDirectory(prefix="bi-data-reconcile-") as tmp:
        root=Path(tmp)
        def merged(left,base,right):
            for name,value in (("local",left),("base",base),("new",right)):
                (root/name).write_bytes(value.encode("utf-8"))
            result=subprocess.run(["git","merge-file","-p",str(root/"local"),str(root/"base"),str(root/"new")],
                capture_output=True,timeout=20)
            if result.returncode!=0:
                raise RuntimeError("DATA_WORKSPACE_CONFLITO_REAL: conciliação não aplicada; arquivo local preservado.")
            return result.stdout.decode("utf-8")
        candidate=merged(local_text,base_text,new_text)
        # A reverse reconciliation must recover all local bytes. This prevents
        # silently dropping a local customization even when git reports success.
        if merged(candidate,new_text,base_text)!=local_text:
            raise RuntimeError("DATA_WORKSPACE_REVERSAO_DIVERGENTE: arquivo local preservado.")
        return candidate

def patch_data(s):
    raw=s.encode()
    blob=hashlib.sha1(("blob "+str(len(raw))+"\0").encode()+raw).hexdigest()
    if blob=="b12964d6f69b111f8ec90131f1677e88ac37af0a":return s
    target=get(DATA).decode()
    if blob in ("6fecfb7590d078def49dc72740186bc6849f20fe","a2e92918ef28fb90594027d85744b46b2fd5b232","a465b6645948ac1ddb88aff376549699943a9a1a"):
        return target
    # Last confirmed local installation: quick scan with the integrated legacy
    # DataWorkspace. Do not choose an arbitrary base on similarity.
    if ('import {KnowledgeModelProposal} from "./KnowledgeCompilerPanel.jsx";' not in s
            or '<KnowledgeModelProposal projectId={projectId} fields={fields} analysisId={snapshot.analysis_id}/>' not in s
            or 'import ModelKnowledgeContext from "./ModelKnowledgeContext.jsx";' not in s):
        raise RuntimeError("DATA_WORKSPACE_BASE_NAO_RECONHECIDA: arquivo local preservado.")
    base=git("show","7762cc4509f7add6cda2b2023ffe5d88d2540a6d:"+DATA).decode()
    candidate=merge_data_text(s,base,target)
    for anchor in ('import {DomainManager,DomainModel,domainApi,useDomainRegistry}', 
                   'import DomainFieldReview from "./DomainFieldReview.jsx";',
                   'import DomainPipeline from "./DomainPipeline.jsx";',
                   '<DomainPipeline key={snapshot.analysis_id}',
                   '<DomainFieldReview key={snapshot.analysis_id}',
                   '<DomainModel projectId={projectId}',
                   'domainApi(projectId,"upload",',
                   'domainApi(projectId,"snapshot",',
                   'domainApi(projectId,"adopt",'):
        if candidate.count(anchor)!=1 and anchor!='domainApi(projectId,"snapshot",':
            raise RuntimeError("DATA_WORKSPACE_INTEGRACAO_INCOMPLETA")
        if anchor not in candidate:raise RuntimeError("DATA_WORKSPACE_INTEGRACAO_INCOMPLETA")
    if any(x in candidate for x in ('<KnowledgeModelProposal','<ModelKnowledgeContext','api("upload",','api("analysis/"')):
        raise RuntimeError("DATA_WORKSPACE_ROTAS_ANTIGAS: arquivo local preservado.")
    print("DATA_WORKSPACE_CONCILIADO | alterações locais preservadas por reconciliação reversível",flush=True)
    return candidate
def local(n):
    p=ROOT/n
    if p.is_symlink() or not p.resolve().is_relative_to(ROOT.resolve()):raise RuntimeError("CAMINHO_INVALIDO "+n)
    if not p.exists():return None
    if not p.is_file() or p.stat().st_size>3_000_000:raise RuntimeError("ARQUIVO_INVALIDO "+n)
    return p.read_bytes()
def write(n,raw):
    p=ROOT/n
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as out:
        tmp=Path(out.name);out.write(raw);out.flush();os.fsync(out.fileno())
    try:
        os.chmod(tmp,p.stat().st_mode&0o777 if p.exists() else 0o644)
        os.replace(tmp,p)
    finally:tmp.unlink(missing_ok=True)
def health(port,route):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open("http://127.0.0.1:"+str(port)+route,timeout=8) as r:
            return r.status==200
    except OSError:return False
def install():
    if git("branch","--show-current").decode().strip()!="teste/cadastro-filtros-20261113":raise RuntimeError("BRANCH_LOCAL_DIVERGENTE")
    origin=git("remote","get-url","origin").decode().strip().removesuffix(".git")
    if origin not in ("https://github.com/edineilemes-source/bi-factory-seppe","git@github.com:edineilemes-source/bi-factory-seppe","ssh://git@github.com/edineilemes-source/bi-factory-seppe"):raise RuntimeError("ORIGIN_INVALIDO")
    if not all(health(p,r) for p,r in ((8505,"/api/overview"),(8506,"/"),(8506,"/visual-editor/official-8507/index.html"))):raise RuntimeError("SERVICOS_NAO_SAUDAVEIS")
    base=ROOT/".git/knowledge-compiler-v1"
    if not base.is_dir() or base.is_symlink():raise RuntimeError("COMPILADOR_LOCAL_AUSENTE")
    with (base/"install.lock").open("a") as lock:
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        apply()
def known_previous(n,raw):
    for revision in PREVIOUS:
        try:
            if raw==git("show",revision+":"+n):return True
        except subprocess.CalledProcessError:continue
    return False

def apply():
    # Reutiliza o reinício protegido do instalador já versionado.
    helper={"__name__":"bi_restart_helper"}
    exec(compile(get("scripts/bi_factory_knowledge_fast_timeout_install.py"),"<restart_helper>","exec"),helper)
    pids=helper["api_processes"]()
    if len(pids)!=1:raise RuntimeError("PROCESSOS_API_AMBIGUOS")
    names=(*NEW,API,WS,DATA)
    old={n:local(n) for n in names}
    target={}
    for n in NEW:
        raw=get(n)
        if old[n] is not None and old[n]!=raw:
            if n not in UPGRADE or not known_previous(n,old[n]):raise RuntimeError("MODULO_LOCAL_DIVERGENTE "+n)
        target[n]=raw
    for n,fn in ((API,patch_api),(WS,patch_ws),(DATA,patch_data)):
        if old[n] is None:raise RuntimeError("MODULO_LOCAL_AUSENTE "+n)
        target[n]=fn(old[n].decode()).encode()
    # Testes sintéticos no conjunto candidato, sem ler os documentos reais.
    with tempfile.TemporaryDirectory(prefix="bi-integrated-") as temp:
        folder=Path(temp)
        for n,raw in target.items():
            if n.endswith(".py"):compile(raw,n,"exec")
            p=folder/Path(n).name;p.write_bytes(raw)
            if n.endswith(".jsx"):
                subprocess.run(["node","-e","const e=require('esbuild'),f=require('fs');e.transformSync(f.readFileSync(process.argv[1],'utf8'),{loader:'jsx',format:'esm'})",str(p)],cwd=ROOT/"web/bi_factory",check=True,timeout=30)
        subprocess.run([sys.executable,str(folder/"bi_knowledge_integrated.py")],check=True,timeout=30)
        subprocess.run([sys.executable,str(folder/"bi_knowledge_fast_scan.py")],check=True,timeout=30)
        subprocess.run([sys.executable,str(folder/"bi_knowledge_domains.py")],check=True,timeout=30)
        subprocess.run([sys.executable,str(folder/"bi_domain_field_semantics.py")],check=True,timeout=30)
        subprocess.run([sys.executable,str(folder/"bi_domain_conceptual_model.py")],check=True,timeout=30)
    backup=ROOT/".git/bi-factory-bridge-v2/backups"/("compiler-integrated-"+time.strftime("%Y%m%dT%H%M%S")+"-"+SHA[:8])
    backup.mkdir(parents=True,exist_ok=False,mode=0o700)
    manifest={"sha":SHA,"state":"prepared","files":{}}
    for n in names:
        manifest["files"][n]={"existed":old[n] is not None,"after":hashlib.sha256(target[n]).hexdigest()}
        if old[n] is not None:
            p=backup/"original"/n;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(old[n])
    def record(status):
        manifest["state"]=status
        (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
    record("prepared")
    applied=[]
    try:
        for n in names:
            if local(n)!=old[n]:raise RuntimeError("ALTERACAO_CONCORRENTE "+n)
            if old[n]!=target[n]:
                write(n,target[n]);applied.append(n)
        helper["restart_api"](pids[0])
        for p,r in ((8506,"/src/DataWorkspace.jsx"),(8506,"/src/DomainPipeline.jsx"),(8505,"/api/overview"),(8506,"/"),(8506,"/visual-editor/official-8507/index.html"),(8506,"/src/KnowledgeCompilerPanel.jsx"),(8505,"/api/projects/pmcg-financas-publicas/compiler/status"),(8506,"/api/projects/pmcg-financas-publicas/domains/list"),(8506,"/api/projects/pmcg-financas-publicas/compiler/status")):
            if not health(p,r):raise RuntimeError("HEALTH_FALHOU "+str(p)+r)
        record("verified")
        print("MOTORES_MODELAGEM_INTEGRADOS_OK | API 8505 | REACT 8506 | EDITOR 8507 PRESERVADO")
        print("ABRIR: Conhecimento > Aquisição de conhecimento > Domínios; Entrada de dados; Modelagem")
        print("BACKUP="+str(backup.relative_to(ROOT)))
    except BaseException:
        for n in reversed(applied):
            if local(n)!=target[n]:continue
            if old[n] is None:(ROOT/n).unlink()
            else:write(n,old[n])
        record("rolled_back")
        try:
            live=helper["api_processes"]()
            if len(live)<=1:helper["restart_api"](live[0] if live else None)
        except Exception:print("AVISO: verificar API 8505 após rollback.")
        raise

if __name__=="__main__":
    try:install()
    except Exception as e:
        print("BLOCKED: "+str(e).splitlines()[0][:200],flush=True)
        raise SystemExit(2)
