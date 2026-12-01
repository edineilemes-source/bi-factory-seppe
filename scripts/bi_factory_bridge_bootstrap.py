#!/usr/bin/env python3
"""Instala agente BI Bridge V2 fora do checkout sem sobrescrever código ou dados."""
from __future__ import annotations

import os
import re
import signal
import time
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path("/workspaces/bi-factory-seppe")
BRANCH = "feat/ponte-fonte-unica-codespaces-bi-20261130"
AGENT_FILE = "scripts/bi_factory_snapshot_agent.py"
SERVER_FILE = "scripts/bi_factory_preview_server.py"
RECONCILE_FILE = "scripts/bi_factory_reconcile.py"
CANDIDATE_FILE = "scripts/bi_factory_local_candidate.py"
INTEGRATE_FILE = "scripts/bi_factory_integrate_unified.py"
START = "# >>> BI_FACTORY_GITHUB_BRIDGE_V2 >>>"
END = "# <<< BI_FACTORY_GITHUB_BRIDGE_V2 <<<"


def git(*args: str) -> str:
    output = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                            timeout=45)
    if output.returncode:
        raise RuntimeError("GIT_ERROR_" + str(output.returncode))
    return output.stdout


def stop_previous_bridge(target: Path) -> None:
    """Restart only this exact bridge process, never the BI Factory API/UI."""
    found=[]
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        try:
            args=(entry/"cmdline").read_bytes().split(b"\0")
            if (str(target).encode() in args and b"--serve" in args and
                    (entry/"cwd").resolve() == ROOT):
                found.append(int(entry.name))
        except (OSError,PermissionError,ValueError):
            continue
    if len(found)>1:
        raise RuntimeError("MULTIPLOS_AGENTES_DA_PONTE; reinicio preservado")
    for pid in found:
        os.kill(pid,signal.SIGTERM)
        for _ in range(60):
            try:
                os.kill(pid,0)
            except ProcessLookupError:
                break
            time.sleep(.2)
        else:
            raise RuntimeError("AGENTE_ANTIGO_NAO_ENCERROU; inicializacao bloqueada")


def authorized_commit() -> str:
    """Busca diretamente a branch autorizada em ref própria, nunca FETCH_HEAD."""
    # FETCH_HEAD é global ao repositório: o agente residente ou outro fetch
    # pode sobrescrevê-lo enquanto o bootstrap está sendo executado.
    # Resolver a branch por refspec explícito evita esta condição de corrida.
    origin = git("remote", "get-url", "origin").strip().rstrip("/")
    if origin.endswith(".git"):
        origin = origin[:-4]
    valid_origins = {
        "https://github.com/edineilemes-source/bi-factory-seppe",
        "git@github.com:edineilemes-source/bi-factory-seppe",
        "ssh://git@github.com/edineilemes-source/bi-factory-seppe",
    }
    if origin not in valid_origins:
        raise RuntimeError("ORIGIN_DO_REPOSITORIO_NAO_AUTORIZADO")
    ref = "refs/bi-factory-bridge-v2/bootstrap"
    git("fetch", "--no-tags", "origin",
        "+refs/heads/" + BRANCH + ":" + ref)
    sha = git("rev-parse", "--verify", ref + "^{commit}").strip()
    if not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise RuntimeError("COMMIT_REMOTO_NAO_VERIFICADO")
    return sha

def install() -> None:
    if not (ROOT / ".git").is_dir():
        raise RuntimeError("Codespaces nao localizado; nenhuma alteracao executada")
    if not shutil.which("gh"):
        raise RuntimeError("CLI gh indisponivel")
    auth = subprocess.run(["gh", "auth", "status"], cwd=ROOT,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
    if auth.returncode:
        raise RuntimeError("CLI gh nao autenticado")
    sha = authorized_commit()
    content = git("show", sha + ":" + AGENT_FILE)
    server_content = git("show", sha + ":" + SERVER_FILE)
    reconcile_content = git("show", sha + ":" + RECONCILE_FILE)
    candidate_content = git("show", sha + ":" + CANDIDATE_FILE)
    integrate_content = git("show", sha + ":" + INTEGRATE_FILE)
    if ("def parse_request(" not in content or "def serve(" not in content
            or "def launch_preview(" not in content or "def reconcile_checkout(" not in content
            or "def launch_local_candidate(" not in content
            or "def integrate_unified(" not in content):
        raise RuntimeError("Conteudo do agente nao reconhecido")
    if "class PreviewHandler(" not in server_content or "DADOS SINTÉTICOS" not in server_content:
        raise RuntimeError("Servidor sintético não reconhecido")
    if ("def audit(" not in reconcile_content or "def public_report(" not in reconcile_content
            or "def simulate_three_way_merges(" not in reconcile_content):
        raise RuntimeError("Modulo de conciliação não reconhecido")
    if "def copy_local(" not in candidate_content or "def overlay_additions(" not in candidate_content:
        raise RuntimeError("Candidato de código local não reconhecido")
    if "def integrate(" not in integrate_content or "def install_candidate(" not in integrate_content:
        raise RuntimeError("Integrador versionado não reconhecido")
    directory = ROOT / ".git/bi-factory-bridge-v2"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = directory / "agent.py"
    server_target = directory / "preview_server.py"
    reconcile_target = directory / "reconcile.py"
    candidate_target = directory / "local_candidate.py"
    integrate_target = directory / "integrate_unified.py"
    for destination, text in ((target, content), (server_target, server_content),
                              (reconcile_target, reconcile_content),
                              (candidate_target, candidate_content),
                              (integrate_target, integrate_content)):
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=directory, delete=False) as tmp:
            tmp.write(text)
            temporary = Path(tmp.name)
        subprocess.run([sys.executable, "-m", "py_compile", str(temporary)],
                       cwd=ROOT, check=True, timeout=20)
        os.chmod(temporary, 0o700)
        os.replace(temporary, destination)

    # Hook de recuperação ao abrir um terminal; não altera scripts rastreados.
    bashrc = Path.home() / ".bashrc"
    original = bashrc.read_text(encoding="utf-8") if bashrc.exists() else ""
    block = (START + "\n" +
             "if [ -f /workspaces/bi-factory-seppe/.git/bi-factory-bridge-v2/agent.py ]; then\n" +
             "  python3 /workspaces/bi-factory-seppe/.git/bi-factory-bridge-v2/agent.py --ensure >/dev/null 2>&1\n" +
             "fi\n" + END)
    if START in original or END in original:
        if original.count(START) != 1 or original.count(END) != 1:
            raise RuntimeError("Hook anterior ambiguo; bashrc preservado")
        a = original.index(START)
        b = original.index(END) + len(END)
        updated = original[:a] + block + original[b:]
    else:
        updated = original.rstrip("\n") + "\n\n" + block + "\n"
    if updated != original:
        if bashrc.is_symlink():
            raise RuntimeError("bashrc symlink: escrita bloqueada")
        with tempfile.NamedTemporaryFile("w", encoding="utf-8",
                                         dir=bashrc.parent, delete=False) as tmp:
            tmp.write(updated)
            temporary = Path(tmp.name)
        os.chmod(temporary, 0o600)
        os.replace(temporary, bashrc)
    stop_previous_bridge(target)
    subprocess.run([sys.executable, str(target), "--ensure"],
                   cwd=ROOT, check=True, timeout=15)
    print("BI_BRIDGE_V2_BOOTSTRAP_OK; PREVIEW, CONCILIAR, CANDIDATO e INTEGRAR com backup/rollback autorizados; checkout atual ainda preservado.")
    print("Agente reativado ao abrir terminal. Persistencia apos rebuild completo nao homologada.")


if __name__ == "__main__":
    try:
        install()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print("BLOCKED:", type(error).__name__, str(error)[:180])
        raise SystemExit(1)
