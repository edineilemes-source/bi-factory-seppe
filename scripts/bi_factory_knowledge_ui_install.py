#!/usr/bin/env python3
"""Instala interface Conhecimento 3 áreas sem sobrescrever os componentes antigos.

Execução: usar git show de ref Git já buscada. Não toca produtos/PDFs/storage,
nem substitui OfficialKnowledgeSearch ou KnowledgeLibrary locais.
"""
from __future__ import annotations
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile
from urllib.error import URLError
from urllib.request import urlopen
from datetime import datetime, timezone

ROOT=Path("/workspaces/bi-factory-seppe")
REF="refs/bi-factory-bridge-v2/knowledge-ui"
REPO_ORIGINS={
 "https://github.com/edineilemes-source/bi-factory-seppe",
 "git@github.com:edineilemes-source/bi-factory-seppe",
 "ssh://git@github.com/edineilemes-source/bi-factory-seppe",
}
BRANCH_LOCAL="teste/cadastro-filtros-20261113"
BASE="web/bi_factory/src/"
MAIN=BASE+"main.jsx"
NEW=tuple(BASE+x for x in (
 "KnowledgeWorkspace.jsx",
 "KnowledgeSourceSearch.jsx",
 "KnowledgeChat.jsx",
 "KnowledgeLibraryOverview.jsx",
 "knowledge-workspace.css",
))
TARGETS=(*NEW,MAIN)
BACKUPS=ROOT/".git/bi-factory-bridge-v2/backups"


def git(*args: str) -> str:
    p=subprocess.run(["git",*args],cwd=ROOT,capture_output=True,text=True,timeout=55)
    if p.returncode:raise RuntimeError("GIT_"+args[0].upper()+"_FALHOU")
    return p.stdout


def authorized_ref() -> str:
    if not (ROOT/".git").is_dir():
        raise RuntimeError("CHECKOUT_NAO_LOCALIZADO")
    branch=git("branch","--show-current").strip()
    if branch!=BRANCH_LOCAL:raise RuntimeError("BRANCH_LOCAL_NAO_AUTORIZADA")
    origin=git("remote","get-url","origin").strip().rstrip("/")
    if origin.endswith(".git"):origin=origin[:-4]
    if origin not in REPO_ORIGINS:raise RuntimeError("ORIGIN_NAO_AUTORIZADO")
    sha=git("rev-parse","--verify",REF+"^{commit}").strip()
    if not re.fullmatch(r"[0-9a-f]{40}",sha):raise RuntimeError("SHA_NAO_VERIFICADO")
    return sha


def git_bytes(sha: str, name: str) -> bytes:
    if name not in NEW and name!="scripts/bi_factory_local_candidate.py":
        raise RuntimeError("CAMINHO_NAO_AUTORIZADO")
    p=subprocess.run(["git","show",sha+":"+name],cwd=ROOT,capture_output=True,timeout=30)
    if p.returncode or len(p.stdout)>200000 or not p.stdout:
        raise RuntimeError("ARQUIVO_REMOTO_INDISPONIVEL")
    return p.stdout


def main_patch(source: str) -> str:
    """Substitui SOMENTE import e ocorrência do componente da página Conhecimento."""
    if 'import KnowledgeWorkspace from "./KnowledgeWorkspace"' in source:
        if source.count("<KnowledgeWorkspace")!=1:
            raise RuntimeError("ROTA_CONHECIMENTO_AMBIGUA")
        return source
    patterns=(
      (r'(?m)^import\s+OfficialKnowledgeSearch\s+from\s+["\']\./OfficialKnowledgeSearch(?:\.jsx)?["\'];?[ \t]*$',"OfficialKnowledgeSearch"),
      (r'(?m)^import\s+KnowledgeStart\s+from\s+["\']\./KnowledgeStart(?:\.jsx)?["\'];?[ \t]*$',"KnowledgeStart"),
    )
    found=[]
    for pattern,name in patterns:
        matches=list(re.finditer(pattern,source))
        if matches:found.append((matches,name))
    if len(found)!=1 or len(found[0][0])!=1:
        raise RuntimeError("IMPORT_CONHECIMENTO_NAO_UNICO")
    match=found[0][0][0]
    name=found[0][1]
    if source.count("<"+name)!=1:
        raise RuntimeError("COMPONENTE_CONHECIMENTO_NAO_UNICO")
    # Evitar editar um componente não relacionado: o mount deve ocorrer no módulo.
    before=source[:source.index("<"+name)]
    if "Conhecimento" not in before[-700:]:
        raise RuntimeError("ROTA_CONHECIMENTO_NAO_RECONHECIDA")
    updated=(source[:match.start()]+
             'import KnowledgeWorkspace from "./KnowledgeWorkspace";'+source[match.end():])
    updated=updated.replace("<"+name,"<KnowledgeWorkspace",1)
    if updated.count("<KnowledgeWorkspace")!=1 or "<"+name in updated:
        raise RuntimeError("TROCA_CONHECIMENTO_INCOMPLETA")
    return updated


def local_bytes(path: Path) -> bytes | None:
    if path.is_symlink() or not path.resolve().is_relative_to(ROOT.resolve()):
        raise RuntimeError("CAMINHO_FORA_DO_CHECKOUT")
    if not path.exists():return None
    if not path.is_file() or path.stat().st_size>3_000_000:
        raise RuntimeError("ARQUIVO_LOCAL_INVALIDO")
    return path.read_bytes()


def health(route: str) -> bool:
    try:
        with urlopen("http://127.0.0.1:"+route,timeout=6) as res:
            return res.status==200
    except (OSError,URLError,TimeoutError):
        return False


def write_atomic(dest: Path, raw: bytes, mode: int=0o644) -> None:
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as f:
        temp=Path(f.name);f.write(raw)
    try:
        os.chmod(temp,mode)
        os.replace(temp,dest)
    finally:
        if temp.exists():temp.unlink()


def sha256(data: bytes | None) -> str | None:
    return hashlib.sha256(data).hexdigest() if data is not None else None


def install() -> None:
    sha=authorized_ref()
    original=local_bytes(ROOT/MAIN)
    if original is None:raise RuntimeError("MAIN_LOCAL_AUSENTE")
    try:
        patched=main_patch(original.decode("utf-8")).encode("utf-8")
    except UnicodeError as ex:
        raise RuntimeError("MAIN_NAO_UTF8") from ex
    pending={MAIN:patched}
    for name in NEW:
        candidate=git_bytes(sha,name)
        local=local_bytes(ROOT/name)
        if local is not None and local!=candidate:
            raise RuntimeError("COMPONENTE_LOCAL_PERSONALIZADO_"+Path(name).stem.upper())
        pending[name]=candidate
    baseline={name:local_bytes(ROOT/name) for name in TARGETS}
    if not all(health(x) for x in (
        "8505/api/overview","8506/","8506/api/projects",
        "8506/visual-editor/official-8507/index.html"
    )):
        raise RuntimeError("SERVICOS_8505_8506_OU_EDITOR_NAO_SAUDAVEIS")
    # Obter utilitário de cópia sem qualquer execução de arquivo local desconhecido.
    with tempfile.TemporaryDirectory(prefix="bi-factory-knowledge-") as tmp:
        temp=Path(tmp)
        library=(temp/"local_candidate.py")
        library.write_bytes(git_bytes(sha,"scripts/bi_factory_local_candidate.py"))
        spec=importlib.util.spec_from_file_location("bi_local_candidate",library)
        module=importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        snap=temp/"snapshot"
        snap.mkdir()
        copied=module.copy_local(ROOT,snap)
        for name,raw in pending.items():
            out=snap/name
            out.parent.mkdir(parents=True,exist_ok=True)
            out.write_bytes(raw)
        log=temp/"build.log"
        try:
            checks=module.run_static_checks(snap,log)
        except (RuntimeError,OSError,subprocess.TimeoutExpired) as e:
            tail=log.read_text(encoding="utf-8",errors="replace")[-1200:] if log.is_file() else ""
            # Nunca enviar logs locais ou dados pessoais para o GitHub.
            raise RuntimeError("BUILD_CANDIDATO_FALHOU_"+type(e).__name__) from e
    changed={n:pending[n] for n in TARGETS if pending[n]!=baseline[n]}
    if not changed:
        print("CONHECIMENTO_JA_ATUALIZADO | sem gravação")
        return
    backup=BACKUPS/("knowledge-ui-"+datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")+"-"+sha[:8])
    if backup.exists():raise RuntimeError("BACKUP_COLISAO")
    backup.mkdir(parents=True,exist_ok=False,mode=0o700)
    manifest={"sha":sha,"files":{},"state":"prepared"}
    for name,raw in changed.items():
        old=baseline[name]
        manifest["files"][name]={"old_sha256":sha256(old),"new_sha256":sha256(raw),
                                "existed":old is not None}
        if old is not None:
            dest=backup/"original"/name
            dest.parent.mkdir(parents=True,exist_ok=True)
            dest.write_bytes(old)
    (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
    applied=[]
    try:
        # Novos componentes primeiro; entrada principal apenas no fim.
        for name in (*NEW,MAIN):
            if name not in changed:continue
            dest=ROOT/name
            if local_bytes(dest)!=baseline[name]:
                raise RuntimeError("CHECKOUT_MUDOU_NO_MEIO_DA_OPERACAO")
            current_mode=stat.S_IMODE(dest.stat().st_mode) if dest.exists() else 0o644
            write_atomic(dest,changed[name],current_mode)
            applied.append(name)
        for route in ("8505/api/overview","8506/","8506/api/projects",
                      "8506/src/KnowledgeWorkspace.jsx","8506/src/KnowledgeChat.jsx",
                      "8506/src/KnowledgeSourceSearch.jsx",
                      "8506/visual-editor/official-8507/index.html"):
            if not health(route):
                raise RuntimeError("HTTP_NAO_RESPONDEU_"+route.replace("/","_").upper())
        manifest["state"]="applied_and_http_verified"
        (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
        print("CONHECIMENTO_V2_APLICADO | arquivos="+str(len(changed))+
              " | local_copiado="+str(copied["copied"])+
              " | npm_ci_vite_build=OK | 8505_8506_editor8507=OK"+
              " | backup="+str(backup.relative_to(ROOT)))
        print("ABRIR: porta 8506 > Conhecimento > Conversar com o conhecimento")
        print("NOTA: IA generativa local só produz síntese se um modelo estiver configurado.")
    except BaseException:
        for name in reversed(applied):
            dest=ROOT/name
            if local_bytes(dest)!=changed[name]:
                continue  # preserva mudança concorrente do usuário
            old=baseline[name]
            if old is None:
                dest.unlink(missing_ok=True)
            else:
                write_atomic(dest,old)
        manifest["state"]="rollback"
        (backup/"manifest.json").write_text(json.dumps(manifest,indent=2))
        raise


if __name__=="__main__":
    try:
        install()
    except (OSError,RuntimeError,ValueError,subprocess.SubprocessError) as e:
        print("BLOCKED:",str(e).splitlines()[0][:150])
        raise SystemExit(1)
