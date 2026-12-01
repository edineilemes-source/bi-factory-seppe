#!/usr/bin/env python3
"""Integração pontual de módulos BI sobre o checkout personalizado.

O candidato é construído/testado isoladamente. Os seis destinos permitidos
recebem backups reversíveis. Não há git checkout/merge/reset e nem operações
sobre produtos, pastas, PDFs, layouts ou storage.
"""
from __future__ import annotations
import ast
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from urllib.request import urlopen
from urllib.error import URLError

try:
    from local_candidate import copy_local, overlay_additions, run_static_checks, integration_inventory, safe_file
except ModuleNotFoundError:
    from bi_factory_local_candidate import copy_local, overlay_additions, run_static_checks, integration_inventory, safe_file

ROOT = Path("/workspaces/bi-factory-seppe")
BRIDGE = ROOT / ".git/bi-factory-bridge-v2"
TARGETS = (
    "scripts/serve_bi_factory_api.py",
    "scripts/bi_knowledge_memory.py",
    "web/bi_factory/src/main.jsx",
    "web/bi_factory/src/style.css",
    "scripts/bi_business_semantics.py",
    "web/bi_factory/src/FiscalSourcePicker.jsx",
    "scripts/bi_factory_fiscal_catalog.py",
)
ADDITIONS = frozenset(TARGETS[-3:])
PREFIX = "/* BI-FACTORY-UNIFICADO-20261201 */"
PY_MARK = "# BI-FACTORY-UNIFICADO-20261201"


def sha_bytes(data: bytes | None) -> str | None:
    return hashlib.sha256(data).hexdigest() if data is not None else None


def read_optional(root: Path, name: str) -> bytes | None:
    p = root / name
    if p.is_symlink() or not p.resolve().is_relative_to(root.resolve()):
        raise RuntimeError("CAMINHO_SIMBOLICO_OU_FORA_DA_RAIZ")
    if not p.exists():
        return None
    if not p.is_file() or p.stat().st_size > 3_000_000:
        raise RuntimeError("DESTINO_NAO_E_ARQUIVO_REGULAR")
    return p.read_bytes()


def change_api(source: str) -> str:
    if "/api/fiscal-catalog" in source:
        return source  # Preserva rota já implantada.
    if PY_MARK in source:
        raise RuntimeError("API_MARCADOR_INCONSISTENTE")
    anchor = re.search(r"(?m)^    def do_GET\(self\)(?: -> None)?:[ \t]*\n", source)
    if not anchor:
        raise RuntimeError("API_DO_GET_NAO_RECONHECIDO")
    insertion = '''        # BI-FACTORY-UNIFICADO-20261201: catálogo somente leitura.
        if self.path.split("?", 1)[0] == "/api/fiscal-catalog":
            from bi_factory_fiscal_catalog import fiscal_catalog as _bi_catalog
            import json as _bi_json
            try:
                _result = _bi_catalog()
                _status = 200
            except (OSError, ValueError, TypeError):
                _result = {"error": "Não foi possível ler o catálogo fiscal."}
                _status = 500
            _body = _bi_json.dumps(_result, ensure_ascii=False).encode("utf-8")
            self.send_response(_status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(_body)))
            self.end_headers()
            self.wfile.write(_body)
            return
'''
    result = source[:anchor.end()] + insertion + source[anchor.end():]
    ast.parse(result)
    return result


def change_memory(source: str) -> str:
    if "bi_business_semantics" in source:
        return source
    if PY_MARK in source:
        raise RuntimeError("MEMORIA_MARCADOR_INCONSISTENTE")
    tree = ast.parse(source)
    defs = {node.name for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))}
    if not {"memory_status", "index_project"}.issubset(defs):
        raise RuntimeError("MEMORIA_CONTRATOS_AUSENTES")
    bridge = '''

# BI-FACTORY-UNIFICADO-20261201: extensão sem sobrescrever funções locais.
import bi_business_semantics as _bi_semantics
_bi_previous_memory_status = memory_status
_bi_previous_index_project = index_project

def memory_status(project_id):
    result = _bi_previous_memory_status(project_id)
    if isinstance(result, dict) and "semantic_catalog" not in result:
        result = {**result, "semantic_catalog": _bi_semantics.list_catalog(project_id)}
    return result

def index_project(payload):
    if isinstance(payload, dict):
        if payload.get("learn_semantics") is True:
            return _bi_semantics.learn_concepts(payload)
        if payload.get("approve_concept"):
            return _bi_semantics.approve_concept({
                "project_id": payload.get("project_id"),
                "concept": payload.get("approve_concept"),
                "confirmed": payload.get("confirmed"),
            })
    return _bi_previous_index_project(payload)
'''
    result = source.rstrip() + "\n" + bridge
    ast.parse(result)
    return result


def _form_signals(source: str) -> dict[str, int]:
    """Apenas contagens de identificadores estruturais, nunca código de usuário."""
    patterns = {
        "draft": r"\bdraft\b",
        "setDraft": r"\bsetDraft\b",
        "creation_product": r"creation\s*={2,3}\s*['\"]product['\"]",
        "product_name": r"(?i)nome\s+(?:do\s+)?produto",
        "label_name": r"(?i)<label\b[^>]*>\s*nome\b",
        "label_technical": r"(?i)<label\b[^>]*>\s*respons[aá]vel",
        "label_description": r"(?i)<label\b[^>]*>\s*descri[cç][aã]o",
        "draft_name": r"\bdraft\.name\b",
        "draft_owner": r"\bdraft\.technical_owner\b",
        "product_editor": r"<ProductEditor\b",
    }
    return {key: min(99,len(re.findall(pattern,source)))
            for key,pattern in patterns.items()}


def _locate_product_insert(source: str) -> tuple[int, bool]:
    """Seleciona um container JSX de produto, não rótulos repetidos.

    Resultado (posição, exige guarda de criação de produto).
    Funciona com labels personalizadas: injeta apenas no container já
    condicionado a creation=product ou dentro do cadastro compartilhado.
    """
    signals=_form_signals(source)
    if not signals["draft"] or not signals["setDraft"]:
        raise RuntimeError("FORMULARIO_PRODUTO_NAO_RECONHECIDO | sinais="+
                           ",".join(k+":"+str(v) for k,v in signals.items()))
    # Preferência 1: o container só é renderizado para produto.
    # JSX Fragment <> é o padrão da versão remota, mas div/section/form
    # são admitidos se a estrutura e os campos do formulário existirem.
    candidates=[]
    product_cond=re.compile(
        r"\{\s*creation\s*={2,3}\s*(['\"])product\1\s*&&\s*"
        r"(?P<opening><>|<(?:div|section|form)\b[^>]{0,350}>)",
        flags=re.I)
    for m in product_cond.finditer(source):
        near=source[m.end():m.end()+4500]
        if re.search(r"\bdraft\.(?:name|description|technical_owner|type|folder_id)\b",near):
            candidates.append(m.end())
    if len(candidates)==1:
        return candidates[0],False

    # Preferência 2: o bloco inteiro é cadastrado com creation&&.
    # Nessa situação o widget recebe sua PRÓPRIA guarda "product", para
    # não aparecer durante cadastro de pastas/componentes reutilizáveis.
    form_cond=re.compile(
        r"\{\s*creation\s*&&\s*<(?:div|section|form)\b"
        r"(?=[^>]{0,250}\bclassName\s*=\s*['\"][^'\"]*(?:catalogForm|productForm|cadastro))"
        r"[^>]{0,350}>", flags=re.I)
    forms=[]
    for m in form_cond.finditer(source):
        near=source[m.end():m.end()+9000]
        if (re.search(r"creation\s*={2,3}\s*(['\"])product\1",near) and
                re.search(r"\bdraft\.(?:name|description|type|folder_id)\b",near)):
            forms.append(m.end())
    if len(forms)==1:
        return forms[0],True

    # Nenhuma decisão baseada em rótulos como "Nome" ou "Responsável",
    # pois podem existir muitas vezes no cadastro/edição e em pastas.
    report=",".join(k+":"+str(v) for k,v in signals.items())
    report+=(",condicoes:"+str(len(candidates))+",cadastros:"+str(len(forms)))
    raise RuntimeError("FORMULARIO_PRODUTO_NAO_RECONHECIDO | sinais="+report)


def change_main(source: str) -> str:
    if "FiscalSourcePicker" in source:
        return source
    if "draft.fiscal_ano" in source:
        raise RuntimeError("FISCAL_JA_EXISTE_SEM_COMPONENTE")
    point,guard=_locate_product_insert(source)
    imported=list(re.finditer(r"(?m)^import\b[^\n]*;[ \t]*$",source))
    if not imported:
        raise RuntimeError("IMPORTACOES_REACT_NAO_RECONHECIDAS")
    widget=('<FiscalSourcePicker year={draft.fiscal_ano} '
            'bimester={draft.fiscal_bimestre} '
            'onChange={patch=>setDraft(old=>({...old,...patch}))}/>')
    if guard:
        widget='{creation==="product"&&'+widget+'}'
    source=source[:point]+widget+source[point:]
    position=imported[-1].end()
    return source[:position]+'\nimport FiscalSourcePicker from "./FiscalSourcePicker";'+source[position:]


def change_style(source: str) -> str:
    if ".fiscalSourcePicker{" in source or ".fiscalSourcePicker {" in source:
        return source
    return source.rstrip() + """

/* BI-FACTORY-UNIFICADO-20261201: seletor fiscal na ficha de produtos */
.fiscalSourcePicker{border:1px solid #cfdfec;background:#f8fbfe;border-radius:12px;padding:18px;display:grid;gap:9px}
.fiscalSourcePicker h3{margin:0;color:#1c405e;font-size:17px}
.fiscalSourcePicker p{margin:0;color:#536d82;line-height:1.55}
.fiscalSourceControls{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
.fiscalSourcePicker .fiscalSourceStatus{border-top:1px solid #dbe7f0;padding-top:11px;color:#234e71}
.fiscalSourcePicker .fiscalSourceNote{font-size:12px}
.fiscalSourcePicker details{font-size:13px}
.fiscalSourcePicker summary{cursor:pointer;font-weight:600}
.fiscalSourcePicker ul{columns:2;line-height:1.8}
@media(max-width:650px){.fiscalSourceControls{grid-template-columns:1fr}.fiscalSourcePicker ul{columns:1}}
"""


def prepare(root: Path, remote: Path, candidate: Path) -> dict:
    """Copia a versão real e modifica exclusivamente o candidato isolado."""
    copied = copy_local(root, candidate)
    overlay = overlay_additions(remote, root, candidate)
    source_new = "scripts/bi_factory_fiscal_catalog.py"
    remote_fiscal = safe_file(remote, source_new)
    target_fiscal = candidate / source_new
    if not target_fiscal.exists():
        target_fiscal.write_bytes(remote_fiscal.read_bytes())
    updated=[]
    for name, transform in (
        ("scripts/serve_bi_factory_api.py", change_api),
        ("scripts/bi_knowledge_memory.py", change_memory),
        ("web/bi_factory/src/main.jsx", change_main),
        ("web/bi_factory/src/style.css", change_style),
    ):
        f=candidate/name
        if not f.is_file():
            raise RuntimeError("MODULO_LOCAL_AUSENTE")
        original=f.read_text(encoding="utf-8")
        modified=transform(original)
        if modified != original:
            f.write_text(modified,encoding="utf-8")
            updated.append(name)
    inventory=integration_inventory(candidate)
    if not all(inventory.values()):
        raise RuntimeError("INTEGRACAO_INCOMPLETA")
    # Apenas destinos explicitamente permitidos. Nenhuma outra alteração no
    # código local, nem processamento de PDFs e informações pessoais.
    return {"copied":copied["copied"],"added":overlay["new"],
            "updated":updated,"inventory":inventory}


def verify_static(candidate: Path, log: Path) -> dict:
    checks=run_static_checks(candidate,log)
    fiscal=candidate/"scripts/bi_factory_fiscal_catalog.py"
    ast.parse(fiscal.read_text(encoding="utf-8"))
    api=ast.parse((candidate/"scripts/serve_bi_factory_api.py").read_text(encoding="utf-8"))
    if not any(isinstance(x,ast.ClassDef) and any(isinstance(y,ast.FunctionDef)
        and y.name=="do_GET" for y in x.body) for x in api.body):
        raise RuntimeError("HANDLER_API_INVALIDO")
    return checks


def api_process() -> tuple[int,list[str],dict[str,str]]:
    """Aceita somente processo Python da API 8505, com cwd e argv verificados."""
    valid=[]
    for p in Path("/proc").iterdir():
        if not p.name.isdigit():
            continue
        try:
            argv=[x.decode("utf-8") for x in (p/"cmdline").read_bytes().split(b"\0") if x]
            if not argv or (p/"cwd").resolve()!=ROOT:
                continue
            script_ok=any(x in ("scripts/serve_bi_factory_api.py",
                                str(ROOT/"scripts/serve_bi_factory_api.py")) for x in argv)
            if not script_ok or "--port" not in argv:
                continue
            port_index=argv.index("--port")
            if port_index+1>=len(argv) or argv[port_index+1]!="8505":
                continue
            if not ("python" in Path(argv[0]).name.lower()):
                continue
            environ=(p/"environ").read_bytes().split(b"\0")
            env={}
            for item in environ:
                if b"=" in item:
                    k,v=item.split(b"=",1)
                    env[k.decode("utf-8")]=v.decode("utf-8")
            valid.append((int(p.name),argv,env))
        except (OSError,PermissionError,UnicodeError,ValueError):
            continue
    if len(valid)!=1:
        raise RuntimeError("API_8505_PROCESSO_NAO_IDENTIFICADO_UNICAMENTE")
    return valid[0]


def http_health(paths: tuple[str,...]) -> bool:
    for url in paths:
        try:
            with urlopen("http://127.0.0.1:"+url,timeout=4) as response:
                if response.status!=200:
                    return False
        except (OSError,URLError,TimeoutError):
            return False
    return True


def _restart_api(pid: int, argv: list[str], env: dict[str,str], log: Path):
    """Reinicia exclusivamente o PID previamente identificado da API."""
    os.kill(pid,signal.SIGTERM)
    for _ in range(60):
        try:
            os.kill(pid,0)
            if (Path("/proc")/str(pid)/"stat").read_text().split()[2]=="Z":
                break
        except (ProcessLookupError, FileNotFoundError):
            break
        time.sleep(.2)
    else:
        raise RuntimeError("API_ANTIGA_NAO_ENCERROU")
    with log.open("a",encoding="utf-8") as f:
        subprocess.Popen(argv,cwd=ROOT,env=env,stdin=subprocess.DEVNULL,
                         stdout=f,stderr=subprocess.STDOUT,
                         start_new_session=True,close_fds=True)
    for _ in range(40):
        if http_health(("8505/api/overview",)):
            return
        time.sleep(.4)
    raise RuntimeError("API_NAO_REINICIOU")


def _write_atomic(path: Path, raw: bytes):
    path.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
        temp=Path(f.name)
        f.write(raw)
    os.chmod(temp,0o644)
    os.replace(temp,path)


def install_candidate(candidate: Path, number: int, preflight: dict,
                      remote_sha: str, log: Path) -> str:
    """Backup + commit pontual + rollback. Nunca toca storage ou PDFs."""
    pid,argv,env=api_process()   # Bloqueio ANTES de qualquer gravação.
    if not http_health(("8505/api/overview","8506/","8506/api/products",
                        "8506/visual-editor/official-8507/index.html")):
        raise RuntimeError("SERVICOS_PREVIOS_NAO_SAUDAVEIS")
    backup=BRIDGE/"backups"/("issue-"+str(number))
    if backup.exists():
        raise RuntimeError("BACKUP_DESSA_ISSUE_JA_EXISTE")
    pending={}
    baseline={}
    for name in TARGETS:
        existing=read_optional(ROOT,name)
        staged=read_optional(candidate,name)
        if staged is None:
            raise RuntimeError("DESTINO_CANDIDATO_INCOMPLETO")
        baseline[name]=existing
        if staged!=existing:
            pending[name]=staged
    # Recusa qualquer arquivo novo além das 3 adições esperadas.
    if any(name not in ADDITIONS and baseline[name] is None for name in pending):
        raise RuntimeError("ORIGINAL_NAO_EXISTE")
    if not pending:
        return "INTEGRACAO_JA_PRESENTE | nenhum arquivo alterado"
    backup.mkdir(parents=True,mode=0o700)
    manifest={"issue":number,"commit":remote_sha,"paths":{},"result":"prepared"}
    for name in pending:
        original=baseline[name]
        manifest["paths"][name]={"original_sha256":sha_bytes(original),
                                  "new_sha256":sha_bytes(pending[name]),
                                  "existed":original is not None}
        if original is not None:
            target=backup/"original"/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(original)
    (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
    applied=[]
    try:
        for name,raw in pending.items():
            if read_optional(ROOT,name)!=baseline[name]:
                raise RuntimeError("CHECKOUT_ALTERADO_DURANTE_PREPARACAO")
            _write_atomic(ROOT/name,raw)
            applied.append(name)
        _restart_api(pid,argv,env,log)
        if not http_health(("8505/api/overview","8505/api/fiscal-catalog",
                            "8506/","8506/api/products",
                            "8506/api/fiscal-catalog",
                            "8506/visual-editor/official-8507/index.html")):
            raise RuntimeError("ENDPOINTS_INTEGRACAO_FALHARAM")
        manifest["result"]="applied_and_http_verified"
        (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
        return ("INTEGRACAO_APLICADA | issue="+str(number)+
                " | arquivos="+str(len(pending))+
                " | Python,Vite,8505,8506,fiscal-catalog,editor8507=OK"+
                " | backups="+str(backup.relative_to(ROOT))+
                " | checkout preservado fora de destinos permitidos"+
                " | NÃO houve merge dos outros módulos conflitantes")
    except BaseException:
        for name in reversed(applied):
            path=ROOT/name
            original=baseline[name]
            if original is None:
                try:
                    path.unlink()
                except FileNotFoundError:
                    pass
            else:
                _write_atomic(path,original)
        manifest["result"]="rollback"
        (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
        # Mesmo que a API nova responda HTTP, restaurar o processo original
        # depois de devolver seus arquivos. Não manter handlers novos em RAM.
        try:
            old_pid,old_argv,old_env=api_process()
        except RuntimeError:
            old_pid,old_argv,old_env=None,argv,env
        try:
            if old_pid is not None:
                _restart_api(old_pid,old_argv,old_env,log)
            elif not http_health(("8505/api/overview",)):
                with log.open("a",encoding="utf-8") as f:
                    subprocess.Popen(argv,cwd=ROOT,env=env,stdin=subprocess.DEVNULL,
                                     stdout=f,stderr=subprocess.STDOUT,
                                     start_new_session=True,close_fds=True)
        except (OSError,RuntimeError):
            pass
        raise


def integrate(root: Path, remote: Path, number: int, sha: str, log: Path) -> str:
    if root != ROOT or not (root/".git").is_dir():
        raise RuntimeError("CHECKOUT_INCORRETO")
    with tempfile.TemporaryDirectory(prefix="bi-factory-unified-") as tmp:
        candidate=Path(tmp)/"snapshot"
        candidate.mkdir()
        detail=prepare(root,remote,candidate)
        checks=verify_static(candidate,log)
        if not (checks["PYTHON_SYNTAX"] and checks["VITE_BUILD"]):
            raise RuntimeError("CANDIDATO_NAO_COMPILA")
        result=install_candidate(candidate,number,detail,sha,log)
    return result
