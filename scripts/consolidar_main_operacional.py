#!/usr/bin/env python3
"""Consolidate the verified local BI Factory and current remote engines.
Run explicitly in the original Codespace. No checkout changes, data publication,
force push, branch deletion or shared API. Only a validated code tree is promoted.
"""
from __future__ import annotations
import argparse
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import time
import tempfile
from urllib.request import build_opener, ProxyHandler

ROOT=Path("/workspaces/bi-factory-seppe")
REF="refs/bi-consolidation/source"
MAIN_EXPECTED="8fc93d9e41213605feeb63b9e1736bb21ffcc72b"
BRANCH="feat/consolidacao-main-20261208"
API_PORT=8515
UI_PORT=8516
MAX_FILE=4_000_000
# Exact runtime paths / families, no arbitrary files or operational records.
SPECIAL={"requirements.txt","requirements-knowledge.txt","requirements-backup.txt",
         "streamlit_app.py","web/bi_factory/package.json","web/bi_factory/package-lock.json",
         "web/bi_factory/index.html","web/bi_factory/vite.config.js"}
RUNTIME_PREFIXES=("bi_","serve_bi_factory_api","serve_echarts_axes","serve_sala_situacao","siconfi_","importar_rreo","consolidar_rreo","build_fiscal_dw","coletar_stn","secure_backup")
NONRUNTIME=("bi_factory_bridge_","bi_factory_github_agent","bi_factory_patch_agent",
            "bi_factory_snapshot_agent","bi_factory_local_candidate","bi_factory_preview_server",
            "bi_factory_reconcile","bi_factory_integrate_","bi_factory_knowledge_",
            "bi_factory_ollama_","bi_factory_rag_","bi_factory_repair_")
CODE={".py",".js",".jsx",".ts",".tsx",".css",".html",".svg"}
FORBIDDEN={"storage","data","uploads","private","backups","dist","node_modules",
           "__pycache__","cache","tmp","temp","fixtures","test-results","playwright-report"}
# Old model comparisons are not deployment or regression tests.
OLD_WORKFLOWS={".github/workflows/"+n+".yml" for n in ("intelligence-lab","intelligence-tabular-fixtures","intelligence-application","knowledge-operational","knowledge-compiler","bi-knowledge-official","editor-visual-ci","react-legacy-pipeline","bi-bridge-v2")}
OLD_INSTALLERS=("instalar_","implantar_","corrigir_","atualizar_","ativar_editor","install_")
OLD_INSTALLER_TESTS=("test_instalar_","test_knowledge_compat_installer","test_bi_factory_knowledge_","test_bi_factory_rag_","test_bi_factory_ollama_","test_diagnosticar_ia_codespaces")
LAB_EVAL=re.compile(r"scripts/evaluate_intelligence_(?:lab|v[0-9]+)\.py$")
SECRET_PATTERNS=[
    r"-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----",
    r"\b(?:gh[pousr]_[A-Za-z0-9]{25,}|github_pat_[A-Za-z0-9_]{35,}|sk-[A-Za-z0-9_-]{24,}|AKIA[A-Z0-9]{16}|AIza[A-Za-z0-9_-]{30,})\b",
    r"(?i)\b(?:https?|postgres(?:ql)?|mysql)://[^/\s:@]+:[^/\s@]+@",
    r"""(?im)\b(?:api[_-]?key|access[_-]?token|client[_-]?secret|password|senha|secret[_-]?key)\s*(?:=|:)\s*["'][^"'\n]{12,}["']""",
]
def git(root,*args,timeout=120):
    return subprocess.check_output(["git",*args],cwd=root,timeout=timeout)
def run(root,argv,env=None,timeout=900):
    subprocess.run(argv,cwd=root,env=env,check=True,timeout=timeout)
def names(raw):
    return {os.fsdecode(x) for x in raw.split(b"\0") if x}
def allowed(name):
    p=Path(name)
    if p.is_absolute() or ".." in p.parts or any(x.startswith(".") or x in FORBIDDEN for x in p.parts):return False
    if name in SPECIAL:return True
    if len(p.parts)==2 and p.parts[0]=="scripts":
        return p.suffix==".py" and p.stem.startswith(RUNTIME_PREFIXES) and not p.stem.startswith(NONRUNTIME)
    if p.parts[0] in ("core","app") and len(p.parts)>1:return p.suffix in CODE
    if p.parts[:3]==("web","bi_factory","src"):return p.suffix in CODE
    if p.parts[:3]==("web","bi_factory","public"):return p.suffix in CODE
    if p.parts[:2]==("prototypes","editor-visual"):return p.suffix in CODE
    if p.parts[:2]==("experiments","echarts-axes-8507"):return p.suffix in CODE
    return False

def scan(name,raw):
    if len(raw)>MAX_FILE:raise RuntimeError("ARQUIVO_CODIGO_GRANDE: "+name)
    s=raw.decode("utf-8")
    if "\0" in s:raise RuntimeError("ARQUIVO_NAO_TEXTUAL: "+name)
    if any(re.search(pattern,s) for pattern in SECRET_PATTERNS):
        raise RuntimeError("REVISAO_DE_SEGREDO_NECESSARIA: "+name)
    if name.endswith(".py"):ast.parse(s,filename=name)
    return s

def assert_no_lfs(root,rev):
    # Do not disable Git hooks if this snapshot actually requires LFS.
    attrs=git(root,"ls-tree","-r","--name-only",rev).decode().splitlines()
    for name in attrs:
        if Path(name).name==".gitattributes":
            content=git(root,"show",rev+":"+name).decode()
            if re.search(r"(?m)\bfilter=lfs\b",content):
                raise RuntimeError("SNAPSHOT_REQUER_GIT_LFS")
    # git grep checks blobs without checking them out or applying filters.
    r=subprocess.run(["git","grep","-I","-l","-F","-e","version https://git-lfs.github.com/spec/v1",rev,"--"],
        cwd=root,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=120)
    if r.returncode not in (0,1):raise RuntimeError("VERIFICACAO_LFS_FALHOU")
    # Avoid confusing documentation about LFS with a real pointer file.
    for line in r.stdout.decode().splitlines():
        name=line.split(":",1)[1]
        blob=git(root,"show",rev+":"+name)
        if blob.startswith(b"version https://git-lfs.github.com/spec/v1\n") and b"\noid sha256:" in blob:
            raise RuntimeError("SNAPSHOT_CONTEM_PONTEIRO_LFS: "+name)

def add_worktree(root,dest,sha):
    assert_no_lfs(root,sha)
    # Local checkout hooks are machine-specific. Skip them only for this
    # invocation; never edit the original repository's configuration/hooks.
    with tempfile.TemporaryDirectory(prefix="bi-no-checkout-hooks-") as hooks:
        run(root,["git","-c","core.hooksPath="+hooks,"worktree","add","--detach",str(dest),sha])
    if git(dest,"rev-parse","HEAD").decode().strip()!=sha:
        raise RuntimeError("WORKTREE_SHA_INCORRETO")

def inventory(root):
    # Tracked files and nonignored untracked sources only.
    return names(git(root,"ls-files","-z","--cached","--others","--exclude-standard"))

def safe_read(root,name):
    p=root/name
    if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root.resolve()):
        raise RuntimeError("CAMINHO_LOCAL_NAO_SEGURO: "+name)
    return p.read_bytes()


# Verified pre-V2 ancestors: reconcile the three structural modules as a
# coherent set, rather than replacing the installed code with an old overlay.
STRUCTURAL_BASES={
    "scripts/bi_structural_intake.py":"0fe4b69f5533a264bbe5bd832f515ba1cfe776e3",
    "scripts/bi_knowledge_domains.py":"6b9a5589585d1fac3c3c23738cea2feba7cc2c81",
    "scripts/bi_domain_pipeline.py":"5d20ec7447a5d065a97023b7554bfd1370a95123",
}
STRUCTURAL_MARKERS={
    "scripts/bi_structural_intake.py":("derived,report=enrich_csv(derived,report)","MODEL_VERSION"),
    "scripts/bi_knowledge_domains.py":("correct_fields(source,","structural_proposal("),
    "scripts/bi_domain_pipeline.py":("structural.current(source)","structural.refine_dimensional(","structural.grain("),
}

def reconcile_structural(name,local,ancestor,remote):
    # Already current or precisely known previous version.
    if local==remote:return remote
    if local==ancestor:return remote
    with tempfile.TemporaryDirectory(prefix="bi-structural-reconcile-") as d:
        files=[Path(d)/n for n in ("local","ancestor","remote")]
        for p,b in zip(files,(local,ancestor,remote)):p.write_bytes(b)
        proc=subprocess.run(["git","merge-file","-p",*[str(p) for p in files]],
                            stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=30)
        if proc.returncode!=0:
            raise RuntimeError("CONFLITO_ESTRUTURAL_REQUER_REVISAO: "+name)
        return proc.stdout

def reconcile_structural_modules(dest,sha,changed):
    reconciled=[]
    for n,base_ref in STRUCTURAL_BASES.items():
        p=dest/n
        local=p.read_bytes()
        remote=git(dest,"show",sha+":"+n)
        ancestor=git(dest,"show",base_ref+":"+n)
        # Avoid merging current customizations a second time if the required
        # V2 hooks already exist; full integration tests remain mandatory.
        if all(m in local.decode("utf-8") for m in STRUCTURAL_MARKERS[n]):
            continue
        merged=reconcile_structural(n,local,ancestor,remote)
        scan(n,merged)
        if not all(m in merged.decode("utf-8") for m in STRUCTURAL_MARKERS[n]):
            raise RuntimeError("ESTRUTURA_V2_NAO_CONCILIADA: "+n)
        p.write_bytes(merged)
        if n not in changed:changed.append(n)
        reconciled.append(n)
        print("ESTRUTURA_V2_CONCILIADA | "+n,flush=True)
    return reconciled

def ensure_free(port):
    with socket.socket() as s:
        s.settimeout(1)
        if s.connect_ex(("127.0.0.1",port))==0:raise RuntimeError("PORTA_JA_OCUPADA: "+str(port))

def request(port,path):
    opener=build_opener(ProxyHandler({}))
    with opener.open("http://127.0.0.1:"+str(port)+path,timeout=5) as r:
        if r.status!=200:raise RuntimeError("HTTP_"+str(r.status))
        return r.read(2_000_000)
def wait_http(port,path,proc):
    for _ in range(60):
        if proc.poll() is not None:raise RuntimeError("SERVICO_ENCERROU: "+str(port))
        try:return request(port,path)
        except (OSError,RuntimeError):time.sleep(.5)
    raise RuntimeError("SERVICO_NAO_RESPONDE: "+str(port)+path)

def portable_vite(raw):
    s=raw.decode("utf-8")
    pattern=r"""["']http://(?:127\.0\.0\.1|localhost):8505["']"""
    s,count=re.subn(pattern,'("http://127.0.0.1:"+(process.env.BI_FACTORY_API_PORT||"8505"))',s)
    if not count and "BI_FACTORY_API_PORT" not in s:raise RuntimeError("PROXY_VITE_NAO_RECONHECIDO")
    return s.encode()

def private_env(root):
    env={k:os.environ[k] for k in ("PATH","LANG","LC_ALL","TMPDIR","VIRTUAL_ENV") if k in os.environ}
    env["HOME"]=str(root/".local-home")
    env["BI_KNOWLEDGE_OLLAMA_MODEL"]=""
    env["PYTHONDONTWRITEBYTECODE"]="1"
    env["CI"]="true"
    env["PYTHONPATH"]=str(root)
    return env

def prepare_python(root,env):
    """Install declared dependencies inside the isolated release, not 8506."""
    deps=("requirements.txt","requirements-knowledge.txt","requirements-backup.txt")
    for name in deps:
        if not (root/name).is_file():raise RuntimeError("DEPENDENCIAS_AUSENTES: "+name)
    venv=root/".venv"
    if venv.exists() or venv.is_symlink():raise RuntimeError("VENV_CONSOLIDACAO_JA_EXISTE")
    run(root,[sys.executable,"-m","venv",str(venv)],env,timeout=180)
    python=venv/"bin/python"
    if not python.is_file():raise RuntimeError("PYTHON_ISOLADO_AUSENTE")
    # The venv is ignored by Git and no credentials or operational data are
    # copied. Use only the manifest files in the candidate.
    install=[str(python),"-m","pip","--disable-pip-version-check","--no-input","install"]
    for name in deps:install.extend(("-r",name))
    run(root,install,env,timeout=900)
    run(root,[str(python),"-m","pip","check"],env,timeout=60)
    run(root,[str(python),"-c","import pytest, streamlit, pydantic, python_calamine, psycopg, pypdf, cryptography; print('DEPENDENCIAS_PYTHON=OK')"],env,timeout=60)
    env["VIRTUAL_ENV"]=str(venv)
    env["PATH"]=str(venv/"bin")+os.pathsep+env.get("PATH",os.defpath)
    return str(python)

def regression(root,env,python):
    tests=["scripts/test_knowledge_memory.py","scripts/test_knowledge_federated.py",
           "scripts/test_intelligence_application.py","scripts/test_editor_oficial_8507_api.py",
           "scripts/bi_structural_intake.py","scripts/bi_structural_model.py",
           "scripts/bi_data_intake.py","scripts/bi_domain_conceptual_model.py",
           "scripts/bi_domain_field_semantics.py","scripts/bi_knowledge_domains.py",
           "scripts/bi_knowledge_integrated.py","scripts/bi_knowledge_fast_scan.py"]
    for p in tests:
        if not (root/p).is_file():raise RuntimeError("TESTE_AUSENTE: "+p)
        run(root,[python,p],env,timeout=180)
    run(root,["node","scripts/test_echarts_dashboard.js"],env,timeout=60)
    # Preserve the permanent regression suite. No benchmark downloads,
    # no real PostgreSQL connection, no E2E tests against the original 8506.
    run(root,[python,"-m","pytest","-q","tests","--ignore=tests/e2e",
              "-m","not slow and not postgres_integration"],env,timeout=900)

def launch(root,env,python):
    logs=root/".local-logs";logs.mkdir(exist_ok=True)
    env=dict(env);env["BI_FACTORY_API_PORT"]=str(API_PORT);env["BI_KNOWLEDGE_OLLAMA_MODEL"]="qwen3:4b"
    for n in ("storage","sqlite_repository"):
        p=root/n
        if p.is_symlink():raise RuntimeError("DADOS_NAO_ISOLADOS")
    # Fresh storage in the new worktree. Do not copy personal/production data.
    web=root/"web/bi_factory"
    api=None;ui=None
    try:
        with (logs/"api.log").open("ab") as f:
            api=subprocess.Popen([python,"-u","scripts/serve_bi_factory_api.py","--port",str(API_PORT)],
                 cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
        wait_http(API_PORT,"/api/overview",api)
        with (logs/"ui.log").open("ab") as f:
            ui=subprocess.Popen([str(web/"node_modules/.bin/vite"),"--host","0.0.0.0","--port",str(UI_PORT),"--strictPort"],
                 cwd=web,env=env,stdout=f,stderr=subprocess.STDOUT,stdin=subprocess.DEVNULL,start_new_session=True)
        wait_http(UI_PORT,"/",ui)
        for p in ("/api/overview","/api/projects","/api/products","/api/analytics/capabilities","/api/fiscal-catalog","/visual-editor/official-8507/index.html","/echarts-studio.html"):
            wait_http(UI_PORT,p,ui)
        projects=json.loads(request(UI_PORT,"/api/projects"))["projects"]
        pid=projects[0]["id"]
        for p in ("/knowledge-memory","/library","/domains/list","/intelligence-local"):
            wait_http(UI_PORT,"/api/projects/"+pid+p,ui)
        print("PORTAS_VERIFICADAS | API=8515 | UI=8516 | BASE_ISOLADA",flush=True)
        return api,ui
    except BaseException:
        for p in (ui,api):
            if p and p.poll() is None:p.terminate()
        raise

def self_test():
    for n in ("scripts/bi_intelligence_application.py","scripts/bi_structural_model.py",
              "web/bi_factory/src/KnowledgeChat.jsx","core/profiling/field_profiler.py",
              "prototypes/editor-visual/official-8507/app.js"):
        assert allowed(n),n
    for n in ("storage/working/projects/a.json","web/bi_factory/.env","web/bi_factory/src/data/a.js",
              "scripts/install_intelligence_application.py","scripts/bi_factory_snapshot_agent.py","../secrets.py"):
        assert not allowed(n),n
    assert b"BI_FACTORY_API_PORT" in portable_vite(b'const x="http://127.0.0.1:8505";')
    try:scan("bad.py",b'password = "sample-password-for-block"')
    except RuntimeError:pass
    else:raise AssertionError("secret scan")
    assert b"BI_FACTORY_API_PORT" in portable_vite(b"const x='http://localhost:8505';")
    # Reproduce the actual legacy post-checkout hook failure on a throwaway repo.
    with tempfile.TemporaryDirectory(prefix="bi-test-git-lfs-") as folder:
        base=Path(folder);origin=base/"repo";origin.mkdir()
        run(origin,["git","init","-q"])
        run(origin,["git","config","user.name","Test"])
        run(origin,["git","config","user.email","test@example.invalid"])
        (origin/"runtime.py").write_text("value=1\n")
        run(origin,["git","add","runtime.py"])
        run(origin,["git","commit","-qm","fixture"])
        sha=git(origin,"rev-parse","HEAD").decode().strip()
        hooks=origin/".git/hooks";hooks.mkdir(exist_ok=True)
        hook=hooks/"post-checkout";hook.write_text("#!/bin/sh\nexit 2\n");hook.chmod(0o700)
        dest=base/"snapshot"
        add_worktree(origin,dest,sha)
        assert (dest/"runtime.py").read_text()=="value=1\n"
        assert hook.read_text()=="#!/bin/sh\nexit 2\n"
        assert git(origin,"rev-parse","HEAD").decode().strip()==sha
        (origin/".gitattributes").write_text("*.bin filter=lfs diff=lfs merge=lfs -text\n")
        run(origin,["git","add",".gitattributes"])
        run(origin,["git","commit","-qm","LFS attribute fixture"])
        bad=git(origin,"rev-parse","HEAD").decode().strip()
        try:assert_no_lfs(origin,bad)
        except RuntimeError as exc:assert "REQUER_GIT_LFS" in str(exc)
        else:raise AssertionError("LFS guard")
    old=b"alpha=1\n\nbeta=1\n"
    local=b"alpha=2\n\nbeta=1\n"
    remote=b"alpha=1\n\nbeta=2\n"
    assert reconcile_structural("fixture.py",local,old,remote)==b"alpha=2\n\nbeta=2\n"
    assert reconcile_structural("fixture.py",old,old,remote)==remote
    try:reconcile_structural("fixture.py",b"alpha=3\n",b"alpha=1\n",b"alpha=2\n")
    except RuntimeError as exc:assert "CONFLITO_ESTRUTURAL" in str(exc)
    else:raise AssertionError("structural conflict guard")
    print("SELF_TEST_CONSOLIDACAO=OK")

def main():
    if git(ROOT,"branch","--show-current").decode().strip()!="teste/cadastro-filtros-20261113":
        raise RuntimeError("CHECKOUT_ORIGINAL_NAO_RECONHECIDO")
    origin=git(ROOT,"remote","get-url","origin").decode().strip().removesuffix(".git")
    if origin not in ("https://github.com/edineilemes-source/bi-factory-seppe","git@github.com:edineilemes-source/bi-factory-seppe","ssh://git@github.com/edineilemes-source/bi-factory-seppe"):
        raise RuntimeError("ORIGIN_NAO_RECONHECIDO")
    sha=git(ROOT,"rev-parse",REF+"^{commit}").decode().strip()
    current_main=git(ROOT,"ls-remote","origin","refs/heads/main").decode().split()[0]
    if current_main!=MAIN_EXPECTED:raise RuntimeError("MAIN_MUDOU; revisar antes da consolidação")
    ensure_free(API_PORT);ensure_free(UI_PORT)
    dest=ROOT.parent/("bi-factory-consolidada-"+str(time.time_ns()))
    add_worktree(ROOT,dest,sha)
    print("WORKTREE_ISOLADO="+str(dest),flush=True)
    base=names(git(dest,"ls-files","-z"))
    local=inventory(ROOT)
    changed=[];retained=[];new=[]
    for n in sorted(local):
        if not allowed(n):continue
        p=ROOT/n
        if not p.exists():continue
        raw=safe_read(ROOT,n)
        target=dest/n
        if target.exists() and target.read_bytes()==raw:continue
        # Only source/text. Do not copy ignored files, JSON records, databases,
        # images from users, spreadsheets, PDFs, environments or credentials.
        scan(n,raw)
        if n not in base:new.append(n)
        target.parent.mkdir(parents=True,exist_ok=True)
        target.write_bytes(raw);changed.append(n)
    for n in sorted(base-local):
        if allowed(n):retained.append(n)
    structural_reconciled=reconcile_structural_modules(dest,sha,changed)
    # Reject direct operational-root references in the core serving modules;
    # the new app may never point at the old Codespace's storage.
    for n in ("scripts/serve_bi_factory_api.py","scripts/bi_factory_projects.py","scripts/bi_factory_analytics_adapter.py","scripts/bi_factory_catalog.py","scripts/bi_knowledge_library.py","scripts/bi_knowledge_memory.py","scripts/bi_intelligence_application.py","prototypes/editor-visual/server.py","app/components/information_product_registry.py"):
        if (dest/n).is_file() and str(ROOT) in (dest/n).read_text(encoding="utf-8"):
            raise RuntimeError("CAMINHO_FIXO_OPERACIONAL_REQUER_CONCILIACAO: "+n)
    # The latest deployed runtime is authoritative; absence locally does not
    # erase the newer remote modules (e.g. tabular executor).
    required=("scripts/serve_bi_factory_api.py","scripts/bi_intelligence_application.py",
              "scripts/bi_intelligence_tabular_executor.py","scripts/bi_structural_intake.py",
              "scripts/bi_structural_model.py","scripts/bi_data_intake.py","scripts/bi_domain_pipeline.py",
              "web/bi_factory/src/main.jsx","web/bi_factory/src/KnowledgeChat.jsx",
              "web/bi_factory/src/IntelligenceLocal.jsx","prototypes/editor-visual/official-8507/app.js")
    if any(not (dest/n).is_file() for n in required):raise RuntimeError("MODULO_OPERACIONAL_AUSENTE")
    for n,marker in (("scripts/serve_bi_factory_api.py","BI_INTELLIGENCE_APPLICATION_V1"),
                     ("web/bi_factory/src/KnowledgeChat.jsx","BI_INTELLIGENCE_APPLICATION_V1"),
                     ("scripts/bi_knowledge_memory.py","BI_QUICK_CONTEXT_COMPAT_V4")):
        if marker not in (dest/n).read_text():raise RuntimeError("VERSAO_INSTALADA_NAO_CAPTURADA: "+n)
    vite="web/bi_factory/vite.config.js"
    (dest/vite).write_bytes(portable_vite((dest/vite).read_bytes()))
    if vite not in changed:changed.append(vite)
    # Remove obsolete comparison workflows from release tree. Keep reusable
    # V2/V3/V4 helpers, deterministic engines and all regression tests.
    removed=[]
    obsolete=set(OLD_WORKFLOWS)&base
    candidate_old={n for n in base if n.startswith("scripts/") and (
        LAB_EVAL.fullmatch(n) or Path(n).stem.startswith(OLD_INSTALLER_TESTS) or
        (Path(n).stem.startswith(OLD_INSTALLERS) and n!="scripts/install_knowledge_compiler_local.sh" and n!="scripts/instalar_ia_ollama_codespaces.sh"))}
    # Keep any helper still referenced by maintained executable code or tests.
    consumers=[]
    for n in (base|set(changed))-candidate_old-obsolete:
        if n=="scripts/consolidar_main_operacional.py":continue
        if n.startswith(("scripts/","tests/","core/","app/","web/","prototypes/","experiments/")) and Path(n).suffix in CODE|{".sh"}:
            p=dest/n
            if p.is_file() and p.stat().st_size<=MAX_FILE:
                consumers.append(p.read_text(encoding="utf-8",errors="replace"))
    combined="\n".join(consumers)
    obsolete.update(n for n in candidate_old if Path(n).stem not in combined)
    for n in sorted(obsolete):
        run(dest,["git","rm","--",n]);removed.append(n)
    # All generated data is ignored in the canonical tree, including paths
    # added by the later project/product modules.
    ignore=dest/".gitignore"
    with ignore.open("a",encoding="utf-8") as out:
        out.write("\n# Canonical release: operational data and local previews stay outside Git\n/storage/**\n!/storage/**/.gitkeep\n/sqlite_repository/\n/.local-home/\n/.local-logs/\n/.local-test-artifacts/\n**/node_modules/\n**/dist/\n*.sqlite\n*.sqlite3\n*.sqlite3-wal\n*.sqlite3-shm\n*.db\n*.pdf\n*.xlsx\n*.xlsm\n.env.*\n!.env.example\n")
    # Refuse existing tracked operational files, even if inherited from base.
    blocked=[n for n in base if (n.startswith(("storage/","sqlite_repository/")) and not n.endswith("/.gitkeep")) or n.endswith((".sqlite",".sqlite3",".db"))]
    if blocked:raise RuntimeError("DADOS_RASTREADOS_REQUEREM_REVISAO: "+",".join(blocked[:10]))
    changed.append(".gitignore")
    manifest={"source_commit":sha,"local_runtime_files":sorted(changed),
              "local_new_sources":sorted(new),"remote_runtime_retained":retained,
              "structural_reconciled":structural_reconciled,
              "archived_obsolete_paths":removed,"source_sha256":{n:hashlib.sha256((dest/n).read_bytes()).hexdigest() for n in changed},"runtime_ports":{"api":8505,"ui":8506,"test_api":8515,"test_ui":8516},
              "data":"not copied; clean test project","ai":"Qwen3 4B; experimental V6/V7; no automatic approval"}
    p=dest/"docs/CONSOLIDACAO_MANIFESTO.json";p.write_text(json.dumps(manifest,ensure_ascii=False,indent=2)+"\n");changed.append("docs/CONSOLIDACAO_MANIFESTO.json")
    env=private_env(dest);(dest/".local-home").mkdir(exist_ok=True)
    print("CODIGO_LOCAL_CAPTURADO | alterados="+str(len(changed))+" | novos="+str(len(new))+" | remotos_preservados="+str(len(retained)),flush=True)
    # No broad git add. Only explicit reviewed code paths.
    run(dest,["git","add","--",*sorted(set(changed))])
    run(dest,["git","diff","--cached","--check"])
    python=prepare_python(dest,env)
    regression(dest,env,python)
    run(dest/"web/bi_factory",["npm","ci","--ignore-scripts","--no-audit","--no-fund"],env,timeout=360)
    run(dest/"web/bi_factory",["npm","run","build"],env,timeout=300)
    print("REGRESSAO_E_BUILD=OK",flush=True)
    # Test files must not silently change the staged tree.
    if git(dest,"diff","--name-only").strip():raise RuntimeError("TESTE_MODIFICOU_CODIGO_RASTREADO")
    # Keep any generated test data separate from the fresh homologation database.
    for area in ("storage","sqlite_repository"):
        p=dest/area
        if p.exists():
            archive=dest/".local-test-artifacts"/area;archive.parent.mkdir(exist_ok=True)
            p.rename(archive)
            for name in base:
                if name.startswith(area+"/") and name.endswith("/.gitkeep"):
                    target=dest/name;target.parent.mkdir(parents=True,exist_ok=True);target.touch()
    # Start full independent app, with empty storage and local model, not
    # synthetic-only UI or a proxy to the old API.
    api,ui=launch(dest,env,python)
    try:
        note="\n\n### Consolidação da versão principal\n- Código operacional local capturado sobre commit "+sha+"; regressão offline e build aprovados; API/UI isoladas 8515/8516 verificadas por HTTP. Sem dados de produção ou credenciais no Git. Inteligência experimental, validação semântica e de navegador ainda necessárias. Manifesto: docs/CONSOLIDACAO_MANIFESTO.json.\n"
        for n in ("docs/ESTADO_ATUAL.md","docs/DIARIO_TECNICO.md"):
            with (dest/n).open("a",encoding="utf-8") as f:f.write(note)
        run(dest,["git","add","--","docs/ESTADO_ATUAL.md","docs/DIARIO_TECNICO.md"])
        run(dest,["git","diff","--cached","--check"])
        run(dest,["git","commit","-m","release: consolidar BI Factory operacional e motores de inteligência"])
        commit=git(dest,"rev-parse","HEAD").decode().strip()
        # Candidate is independently inspectable; no force, no other branches deleted.
        run(dest,["git","push","origin","HEAD:refs/heads/"+BRANCH])
        print("CANDIDATO_PUBLICADO="+commit,flush=True)
        if git(ROOT,"ls-remote","origin","refs/heads/main").decode().split()[0]!=MAIN_EXPECTED:
            raise RuntimeError("MAIN_MUDOU; candidato preservado, não sobrescrever")
        run(dest,["git","push","origin","HEAD:refs/heads/main"])
        actual=git(ROOT,"ls-remote","origin","refs/heads/main").decode().split()[0]
        if actual!=commit:raise RuntimeError("MAIN_NAO_CONFIRMADA")
        print("MAIN_CONSOLIDADA="+commit,flush=True)
        print("HOMOLOGACAO_READY | PORTA=8516 | API=8515 | DADOS_ISOLADOS | ORIGINAL_8506_PRESERVADA",flush=True)
    except BaseException:
        # Keep candidate files and logs for diagnosis; do not stop original.
        print("CANDIDATO_LOCAL_PRESERVADO="+str(dest),flush=True)
        raise

if __name__=="__main__":
    try:
        if "--self-test" in sys.argv:self_test()
        else:main()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as e:
        print("BLOCKED: "+type(e).__name__+" "+str(e).splitlines()[0][:240],flush=True)
        raise SystemExit(2)
