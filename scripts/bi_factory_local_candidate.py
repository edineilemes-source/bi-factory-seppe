#!/usr/bin/env python3
"""Candidato local BI Factory: snapshot de código, sem tocar checkout ou storage.

A operação lê exclusivamente arquivos de código e recursos estáticos permitidos,
copia-os para diretório temporário e sobrepõe SOMENTE dois módulos novos do
commit remoto verificado. Nunca mescla/reescreve módulos divergentes.
"""
from __future__ import annotations

import ast
import os
from pathlib import Path
import shutil
import subprocess

ROOT = Path("/workspaces/bi-factory-seppe")
ADDITIONS = (
    "scripts/bi_business_semantics.py",
    "web/bi_factory/src/FiscalSourcePicker.jsx",
)
CODE_EXTENSIONS = frozenset((".py", ".js", ".jsx", ".ts", ".tsx", ".css",
                            ".html", ".json", ".svg", ".png", ".jpg",
                            ".jpeg", ".webp", ".ico"))
FILE_SIZE_LIMIT = 3_000_000
TOTAL_SIZE_LIMIT = 85_000_000
COUNT_LIMIT = 1600


def permitted(name: str) -> bool:
    """Allowlist restritiva: nem dados de usuário nem configuração secreta."""
    p = Path(name)
    if p.is_absolute() or ".." in p.parts or any(part.startswith(".") for part in p.parts):
        return False
    if any(part in ("node_modules", "dist", "storage", "uploads", "private",
                    "temp", "tmp", "cache", "data", "backups") for part in p.parts):
        return False
    if name == "requirements-knowledge.txt":
        return True
    if len(p.parts) >= 2 and p.parts[0] == "scripts":
        return len(p.parts) == 2 and p.suffix == ".py"
    if len(p.parts) >= 3 and p.parts[:2] == ("web", "bi_factory"):
        return p.suffix in CODE_EXTENSIONS
    return False


def safe_file(root: Path, name: str) -> Path:
    if not permitted(name):
        raise ValueError("CAMINHO_NAO_AUTORIZADO")
    p = root / name
    if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root.resolve()):
        raise ValueError("ARQUIVO_AUSENTE_OU_FORA_DA_RAIZ")
    if p.stat().st_size > FILE_SIZE_LIMIT:
        raise ValueError("ARQUIVO_GRANDE_DEMAIS")
    return p


def files(root: Path) -> list[str]:
    """Descobre só código da árvore local, inclusive componentes não rastreados."""
    names=set()
    for base in (root / "scripts", root / "web/bi_factory"):
        if not base.is_dir() or base.is_symlink():
            continue
        for current, dirs, filenames in os.walk(base, followlinks=False):
            dirs[:]=[d for d in dirs if d not in
                     ("node_modules","dist","storage","uploads","private",
                      "temp","tmp","cache","data","backups")
                     and not d.startswith(".")
                     and not (Path(current)/d).is_symlink()]
            for filename in filenames:
                n=(Path(current)/filename).relative_to(root).as_posix()
                if permitted(n):
                    names.add(n)
            if len(names)>COUNT_LIMIT:
                raise ValueError("QUANTIDADE_DE_ARQUIVOS_EXCESSIVA")
    if (root / "requirements-knowledge.txt").is_file():
        names.add("requirements-knowledge.txt")
    return sorted(names)


def copy_local(root: Path, candidate: Path) -> dict:
    total = 0
    copied = []
    for name in files(root):
        origin = safe_file(root, name)
        size = origin.stat().st_size
        total += size
        if total > TOTAL_SIZE_LIMIT:
            raise ValueError("VOLUME_EXCESSIVO_DE_CODIGO")
        out = candidate / name
        out.parent.mkdir(parents=True, exist_ok=True)
        # Coleta do conteúdo uma única vez. Não preserva links nem permissions.
        out.write_bytes(origin.read_bytes())
        copied.append(name)
    return {"copied": len(copied), "bytes": total, "files": copied}


def overlay_additions(remote: Path, local: Path, candidate: Path) -> dict:
    installed = []
    existing = []
    for name in ADDITIONS:
        origin = safe_file(remote, name)
        target = candidate / name
        original_local = local / name
        if original_local.exists() or original_local.is_symlink() or target.exists():
            existing.append(name)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(origin.read_bytes())
        installed.append(name)
    return {"new": installed, "already_local": existing}


def integration_inventory(candidate: Path) -> dict:
    """Somente indicadores, nunca o código da interface ou da memória."""
    main = candidate / "web/bi_factory/src/main.jsx"
    memory = candidate / "scripts/bi_knowledge_memory.py"
    api = candidate / "scripts/serve_bi_factory_api.py"
    text_main = main.read_text(encoding="utf-8",errors="replace") if main.is_file() else ""
    text_memory = memory.read_text(encoding="utf-8",errors="replace") if memory.is_file() else ""
    text_api = api.read_text(encoding="utf-8",errors="replace") if api.is_file() else ""
    return {
        "fiscal_picker_imported": 'FiscalSourcePicker' in text_main,
        "semantic_module_imported": "bi_business_semantics" in text_memory,
        "fiscal_catalog_route_present": "/api/fiscal-catalog" in text_api,
        "knowledge_memory_route_present": "knowledge-memory" in text_api,
    }


def run_static_checks(candidate: Path, log: Path) -> dict:
    """Testa isoladamente o código real da branch local; sem servidor real."""
    required = (
        "scripts/serve_bi_factory_api.py",
        "scripts/bi_knowledge_memory.py",
        "scripts/bi_business_semantics.py",
        "web/bi_factory/package-lock.json",
        "web/bi_factory/package.json",
        "web/bi_factory/index.html",
    )
    if any(not (candidate / n).is_file() for n in required):
        raise RuntimeError("CANDIDATO_INCOMPLETO")
    mods = (
        "scripts/serve_bi_factory_api.py",
        "scripts/bi_knowledge_memory.py",
        "scripts/bi_business_semantics.py",
    )
    for module in mods:
        ast.parse((candidate / module).read_text(encoding="utf-8"), filename=module)
    result = {"PYTHON_SYNTAX": True}
    web = candidate / "web/bi_factory"
    env={k:os.environ[k] for k in ("PATH","LANG","LC_ALL","TMPDIR") if k in os.environ}
    env["HOME"]=str(candidate)
    env["npm_config_cache"]=str(candidate/".npm-cache")
    env["CI"]="true"
    env["NODE_ENV"]="development"
    with log.open("a",encoding="utf-8") as output:
        for argv,timeout in (
            (["npm","ci","--ignore-scripts","--no-audit","--no-fund"],240),
            (["npm","exec","--no","--","vite","build"],180),
        ):
            proc = subprocess.run(argv,cwd=web,stdin=subprocess.DEVNULL,
                                  stdout=output,stderr=subprocess.STDOUT,
                                  timeout=timeout,check=False,env=env)
            if proc.returncode:
                raise RuntimeError("CANDIDATO_" + ("NPM_CI" if "ci" in argv else "VITE_BUILD") + "_FALHOU")
    if not (web / "dist/index.html").is_file():
        raise RuntimeError("CANDIDATO_BUILD_AUSENTE")
    result.update({"NPM_CI":True,"VITE_BUILD":True})
    return result
