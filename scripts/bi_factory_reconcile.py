#!/usr/bin/env python3
"""Auditoria conservadora de integração: compara commit remoto, ancestral e checkout local.

Somente leitura. Não usa git apply, checkout, reset, merge nem escreve em storage.
Detalhes dos arquivos (conteúdo, diffs, dados) nunca são enviados ao GitHub.
"""
from __future__ import annotations

from collections import Counter
import hashlib
from pathlib import Path
import subprocess
import tempfile

ROOT = Path("/workspaces/bi-factory-seppe")

def selected(path: str) -> bool:
    """Inclui apenas código executável diretamente relacionado ao BI Factory."""
    if path.startswith(("storage/", ".git/", "node_modules/")):
        return False
    if path in {
        "web/bi_factory/vite.config.js",
        "web/bi_factory/package.json",
        "web/bi_factory/package-lock.json",
        "scripts/serve_bi_factory_api.py",
        "scripts/bi_factory_projects.py",
        "scripts/bi_business_semantics.py",
        "scripts/bi_knowledge_library.py",
        "scripts/bi_knowledge_memory.py",
        "scripts/start_bi_factory_codespaces.sh",
        "scripts/autostart_bi_factory_codespaces.sh",
    }:
        return True
    return (
        (path.startswith("web/bi_factory/src/") and
         path.endswith((".jsx", ".js", ".css", ".ts", ".tsx")))
        or (path.startswith("web/bi_factory/public/") and
            path.endswith((".js", ".css", ".html", ".json", ".svg", ".png")))
    )

def digest(root: Path, name: str) -> str | None:
    item=root/name
    if item.is_symlink() or not item.resolve().is_relative_to(root.resolve()):
        return "!SYMLINK"
    if not item.is_file():
        return None
    return hashlib.sha256(item.read_bytes()).hexdigest()

def classify(base: str | None, remote: str | None, local: str | None) -> str:
    if "!SYMLINK" in (base,remote,local):
        return "BLOCK_SYMLINK"
    if local == remote:
        return "IGUAL"
    if base is None:
        if local is None and remote is not None:
            return "REMOTO_NOVO"
        if remote is None:
            return "LOCAL_NOVO"
        return "CONFLITO_NOVOS"
    if remote is None:
        return "REMOTO_REMOVEU" if local == base else "CONFLITO_REMOCAO"
    if local == base:
        return "REMOTO_APENAS"
    if remote == base:
        return "LOCAL_APENAS"
    return "CONFLITO_DUAS_PONTAS"

def tracked(root: Path) -> set[str]:
    proc=subprocess.run(
        ["git","ls-files","-z"],cwd=root,capture_output=True,timeout=12,check=True)
    return {p.decode("utf-8","replace") for p in proc.stdout.split(b"\0") if p}

def audit(base: Path,remote: Path,local: Path) -> dict:
    candidates = set()
    for parent in (base, remote):
        candidates.update(
            p.relative_to(parent).as_posix()
            for p in parent.rglob("*") if p.is_file() or p.is_symlink())
    candidates.update(tracked(local))
    # Consider untracked files only where remote has an equivalent path.
    statuses={}
    for p in sorted(candidates):
        if not selected(p):
            continue
        statuses[p]=classify(digest(base,p),digest(remote,p),digest(local,p))
    counts=dict(Counter(statuses.values()))
    conflicts=[p for p,s in statuses.items() if s.startswith("CONFLITO") or s=="BLOCK_SYMLINK"]
    safe_add=[p for p,s in statuses.items() if s in ("REMOTO_APENAS","REMOTO_NOVO")]
    local_only=[p for p,s in statuses.items() if s in ("LOCAL_APENAS","LOCAL_NOVO")]
    removed=[p for p,s in statuses.items() if s=="REMOTO_REMOVEU"]
    return {"statuses":statuses,"counts":counts,"total":len(statuses),
            "conflicts":conflicts,"safe_candidates":safe_add,
            "local_only":local_only,"remote_deletions":removed,
            "ready":len(conflicts)==0 and not removed}

def simulate_three_way_merges(base: Path, remote: Path, local: Path, summary: dict) -> dict:
    """Executa git merge-file em cópias temporárias; não aplica nada ao checkout.

    A saída mesclada nunca é publicada, apenas contagem e nomes de código.
    Uma mescla textual limpa não comprova equivalência funcional.
    """
    clean=[]
    manual=[]
    blocked=[]
    for name in summary["conflicts"]:
        status=summary["statuses"][name]
        if status not in ("CONFLITO_DUAS_PONTAS","CONFLITO_NOVOS"):
            blocked.append(name)
            continue
        if not selected(name) or name.endswith(".png"):
            blocked.append(name)
            continue
        original=[]
        permitted=True
        for root in (local,base,remote):
            item=root/name
            try:
                resolved=item.resolve()
                if not resolved.is_relative_to(root.resolve()) or item.is_symlink():
                    permitted=False
                    break
                data=item.read_bytes() if item.is_file() else b""
                if len(data)>2_000_000 or b"\0" in data:
                    permitted=False
                    break
                original.append(data)
            except (OSError,ValueError):
                permitted=False
                break
        if not permitted:
            blocked.append(name)
            continue
        with tempfile.TemporaryDirectory(prefix="bi-bridge-merge-dryrun-") as temp:
            files=[]
            for filename,data in zip(("local","base","remote"),original):
                dest=Path(temp)/filename
                dest.write_bytes(data)
                files.append(str(dest))
            try:
                process=subprocess.run(
                    ["git","merge-file","-p","--diff3",*files],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                    timeout=20, check=False)
            except (OSError,subprocess.TimeoutExpired):
                blocked.append(name)
                continue
        if process.returncode==0:
            clean.append(name)
        elif 0<process.returncode<128:
            manual.append(name)
        else:
            blocked.append(name)
    return {"textual_clean":clean,"manual_conflict":manual,"blocked":blocked}

def public_report(summary: dict, sha: str, base_sha: str, local_branch: str) -> str:
    # Never output file contents, diffs, tokens, environment or storage names.
    def sample(group: str,limit: int = 12) -> str:
        data=summary[group]
        return ", ".join(data[:limit]) + (" (+mais)" if len(data)>limit else "") or "-"
    counts=summary["counts"]
    simulation=summary.get("merge_simulation")
    extra=""
    if simulation is not None:
        extra=("\nSIMULACAO_MERGE_3VIAS: mesclas_textuais_limpas=" +
               str(len(simulation["textual_clean"])) +
               " | ainda_conflitantes=" + str(len(simulation["manual_conflict"])) +
               " | bloqueados=" + str(len(simulation["blocked"])) +
               "\nMESCLA_TEXTUAL_LIMPA_REQUER_TESTES: " +
               (", ".join(simulation["textual_clean"][:12]) or "-") +
               "\nMESCLA_MANUAL_NECESSARIA: " +
               (", ".join(simulation["manual_conflict"][:12]) or "-") +
               "\nMESCLA_BLOQUEADA: " +
               (", ".join(simulation["blocked"][:12]) or "-") +
               "\nATENCAO: mescla textual limpa nao significa homologacao funcional.")
    return (
        "CONCILIACAO_" + ("SEM_CONFLITOS" if summary["ready"] else "REQUER_REVISAO") +
        " | sha=" + sha + " | ancestral=" + base_sha +
        " | branch_local=" + local_branch +
        " | arquivos_codigo=" + str(summary["total"]) +
        " | iguais=" + str(counts.get("IGUAL",0)) +
        " | novos_remotos=" + str(counts.get("REMOTO_NOVO",0)) +
        " | alterados_remotos=" + str(counts.get("REMOTO_APENAS",0)) +
        " | personalizados_locais=" + str(len(summary["local_only"])) +
        " | conflitos=" + str(len(summary["conflicts"])) +
        " | remocoes_remotas=" + str(len(summary["remote_deletions"])) +
        "\nCOMPATIVEIS_REMOTOS: " + sample("safe_candidates") +
        "\nPERSONALIZACOES_PRESERVAR: " + sample("local_only") +
        "\nCONFLITOS_NAO_SOBRESCREVER: " + sample("conflicts") +
        "\nREMOCOES_NAO_EXECUTAR: " + sample("remote_deletions") +
        extra +
        "\nSOMENTE_LEITURA | checkout/API/storage preservados | "
        "nenhuma promocao para 8506 foi executada."
    )
