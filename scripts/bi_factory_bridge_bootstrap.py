#!/usr/bin/env python3
"""Instala agente BI Bridge V2 fora do checkout sem sobrescrever código ou dados."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path("/workspaces/bi-factory-seppe")
BRANCH = "feat/ponte-fonte-unica-codespaces-bi-20261130"
AGENT_FILE = "scripts/bi_factory_snapshot_agent.py"
START = "# >>> BI_FACTORY_GITHUB_BRIDGE_V2 >>>"
END = "# <<< BI_FACTORY_GITHUB_BRIDGE_V2 <<<"


def git(*args: str) -> str:
    output = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True,
                            timeout=45)
    if output.returncode:
        raise RuntimeError("GIT_ERROR_" + str(output.returncode))
    return output.stdout


def install() -> None:
    if not (ROOT / ".git").is_dir():
        raise RuntimeError("Codespaces nao localizado; nenhuma alteracao executada")
    if not shutil.which("gh"):
        raise RuntimeError("CLI gh indisponivel")
    auth = subprocess.run(["gh", "auth", "status"], cwd=ROOT,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20)
    if auth.returncode:
        raise RuntimeError("CLI gh nao autenticado")
    sha = git("rev-parse", "FETCH_HEAD").strip()
    remote = git("ls-remote", "origin", "refs/heads/" + BRANCH).strip()
    if not remote or remote.split()[0] != sha:
        raise RuntimeError("FETCH_HEAD nao corresponde a branch autorizada")
    content = git("show", sha + ":" + AGENT_FILE)
    if "def parse_request(" not in content or "def serve(" not in content:
        raise RuntimeError("Conteudo do agente nao reconhecido")
    directory = ROOT / ".git/bi-factory-bridge-v2"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    target = directory / "agent.py"
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=directory, delete=False) as tmp:
        tmp.write(content)
        temporary = Path(tmp.name)
    subprocess.run([sys.executable, "-m", "py_compile", str(temporary)],
                   cwd=ROOT, check=True, timeout=20)
    os.chmod(temporary, 0o700)
    os.replace(temporary, target)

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
    subprocess.run([sys.executable, str(target), "--ensure"],
                   cwd=ROOT, check=True, timeout=15)
    print("BI_BRIDGE_V2_BOOTSTRAP_OK; checkout, branch, catalogo, PDFs e layouts preservados.")
    print("Agente reativado ao abrir terminal. Persistencia apos rebuild completo nao homologada.")


if __name__ == "__main__":
    try:
        install()
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        print("BLOCKED:", type(error).__name__, str(error)[:180])
        raise SystemExit(1)
