#!/usr/bin/env python3
"""BI Factory V2: GitHub Issues -> diagnóstico, abertura e validação por SHA.
Não faz checkout, patch, merge, migração, publicação ou escrita no storage BI.
"""
from __future__ import annotations
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tarfile
import tempfile
import time
from urllib.request import urlopen
from urllib.error import URLError

ROOT = Path("/workspaces/bi-factory-seppe")
REPO = "edineilemes-source/bi-factory-seppe"
OWNER = "edineilemes-source"
TITLES = {f"[BI-BRIDGE] {x}": x for x in ("DIAGNOSTICO", "VALIDAR", "ABRIR")}
PROFILES = frozenset(("basic", "knowledge", "ui", "full"))
BRANCH = re.compile(r"(?:feat|fix|homolog|test|codespace-working)(?:/[A-Za-z0-9._/-]+)?\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
STATE = ROOT / ".git/bi-bridge-v2-processed.json"
LOCK = ROOT / ".git/bi-bridge-v2.lock"
LOG = Path("/tmp/bi-factory-bridge-v2")


def gh(*args: str) -> str:
    p = subprocess.run(["gh", *args], cwd=ROOT, capture_output=True,
                       text=True, timeout=45)
    if p.returncode:
        raise RuntimeError("GITHUB_CLI_INDISPONIVEL")
    return p.stdout.strip()


def command(args: list[str], cwd: Path, timeout: int, log: Path) -> None:
    with log.open("a", encoding="utf-8") as output:
        process = subprocess.Popen(args, cwd=cwd, stdin=subprocess.DEVNULL,
                                   stdout=output, stderr=subprocess.STDOUT,
                                   start_new_session=True)
        try:
            code = process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            raise RuntimeError("TIMEOUT")
    if code:
        raise RuntimeError("EXIT_" + str(code))


def parse_request(body: str) -> dict:
    try:
        value = json.loads(body)
    except (ValueError, TypeError) as exc:
        raise ValueError("JSON_INVALIDO") from exc
    if not isinstance(value, dict) or set(value) != {"branch", "commit", "profile"}:
        raise ValueError("CAMPOS_INVALIDOS")
    branch, sha, profile = (value[k] for k in ("branch", "commit", "profile"))
    if not all(isinstance(x, str) for x in (branch, sha, profile)):
        raise ValueError("TIPOS_INVALIDOS")
    if not BRANCH.fullmatch(branch) or ".." in branch or "//" in branch or branch.endswith("/"):
        raise ValueError("BRANCH_NAO_AUTORIZADA")
    if not SHA.fullmatch(sha) or profile not in PROFILES:
        raise ValueError("SHA_OU_PERFIL_INVALIDO")
    return value


def verify(branch: str, sha: str, log: Path) -> None:
    # Apenas busca objetos: checkout local e branch não são modificados.
    command(["git", "fetch", "--no-tags", "origin", "refs/heads/" + branch],
            ROOT, 120, log)
    remote = subprocess.run(["git", "rev-parse", "FETCH_HEAD"], cwd=ROOT,
                            text=True, capture_output=True, timeout=10, check=True).stdout.strip()
    found = subprocess.run(["git", "merge-base", "--is-ancestor", sha, remote],
                           cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    if found.returncode:
        raise RuntimeError("SHA_FORA_DA_BRANCH_REMOTA")


def archive_snapshot(sha: str, path: Path) -> None:
    tar_path = path.parent / "snapshot.tar"
    with tar_path.open("wb") as data:
        p = subprocess.run(["git", "archive", "--format=tar", sha], cwd=ROOT,
                           stdout=data, stderr=subprocess.DEVNULL, timeout=90)
    if p.returncode:
        raise RuntimeError("GIT_ARCHIVE_FALHOU")
    with tarfile.open(tar_path) as data:
        members = data.getmembers()
        if any(not (x.isfile() or x.isdir()) or x.name.startswith("/")
               or ".." in Path(x.name).parts for x in members):
            raise RuntimeError("ARCHIVE_INSEGURO")
        data.extractall(path, filter="data")
    tar_path.unlink()


def validate(request: dict, number: int) -> str:
    branch, sha, profile = (request[k] for k in ("branch", "commit", "profile"))
    log = LOG / ("issue-" + str(number) + ".log")
    verify(branch, sha, log)
    with tempfile.TemporaryDirectory(prefix="bi-factory-bridge-") as temp:
        code = Path(temp) / "snapshot"
        code.mkdir()
        archive_snapshot(sha, code)
        core = ["scripts/serve_bi_factory_api.py", "scripts/bi_factory_github_agent.py"]
        if any(not (code / x).is_file() for x in core):
            raise RuntimeError("CODIGO_BASE_AUSENTE")
        steps = [("PYTHON_SYNTAX", [sys.executable, "-m", "py_compile", *core], code, 60)]
        if profile in ("knowledge", "full"):
            for name in ("scripts/test_knowledge_federated.py", "scripts/test_knowledge_memory.py"):
                if not (code / name).is_file():
                    raise RuntimeError("TESTE_AUSENTE")
                steps.append((Path(name).stem.upper(), [sys.executable, name], code, 180))
        if profile in ("ui", "full"):
            web = code / "web/bi_factory"
            if not (web / "package-lock.json").is_file():
                raise RuntimeError("LOCKFILE_AUSENTE")
            steps.extend([
                ("NPM_CI", ["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], web, 240),
                ("VITE_BUILD", ["npm", "run", "build"], web, 180),
            ])
        passed = []
        for label, cmd, cwd, timeout in steps:
            try:
                command(cmd, cwd, timeout, log)
            except Exception as exc:
                raise RuntimeError(label + "_" + str(exc)) from exc
            passed.append(label)
    return ("SUCCESS | commit=" + sha + " | branch=" + branch + " | profile=" + profile +
            " | " + ",".join(passed) +
            " | snapshot temporário removido; checkout/dados originais preservados")


def diagnose() -> str:
    branch = subprocess.run(["git", "branch", "--show-current"], cwd=ROOT,
                            capture_output=True, text=True, timeout=10).stdout.strip()
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT,
                           capture_output=True, text=True, timeout=12).stdout.strip()
    parts = ["DIAGNOSTICO", "branch_local=" + branch,
             "checkout_modificado=" + ("sim" if dirty else "nao")]
    for port, route in ((8505, "/api/overview"), (8506, "/")):
        try:
            with urlopen("http://127.0.0.1:" + str(port) + route, timeout=3) as response:
                status = str(response.status)
        except (URLError, OSError, TimeoutError):
            status = "indisponivel"
        parts.append(str(port) + "=" + status)
    return " | ".join(parts) + " | somente leitura"


def report(number: int, message: str) -> None:
    gh("issue", "comment", str(number), "--repo", REPO, "--body", message[:3500])


def cycle() -> None:
    try:
        seen = set(json.loads(STATE.read_text(encoding="utf-8")))
    except (FileNotFoundError, ValueError):
        seen = set()
    items = json.loads(gh("issue", "list", "--repo", REPO, "--state", "open",
                          "--limit", "100", "--json", "number,title,body,author"))
    for item in items:
        number = item.get("number")
        action = TITLES.get(item.get("title"))
        if not isinstance(number, int) or number in seen or not action:
            continue
        if item.get("author", {}).get("login", "").lower() != OWNER:
            continue
        seen.add(number)
        STATE.write_text(json.dumps(sorted(seen)), encoding="utf-8")
        try:
            report(number, "Recebida pelo agente restrito BI Bridge V2.")
            if action == "DIAGNOSTICO":
                outcome = diagnose()
            elif action == "VALIDAR":
                outcome = validate(parse_request(item.get("body") or ""), number)
            else:
                command(["bash", "scripts/start_bi_factory_codespaces.sh"], ROOT, 195,
                        LOG / "open.log")
                outcome = ("SUCCESS | Serviços locais 8505 e 8506 verificados. "
                           "Isso NÃO implanta o SHA de uma branch remota.")
            report(number, outcome)
        except Exception as exc:
            # Issues públicas recebem apenas códigos de erro, nunca logs ou credenciais.
            code = re.sub(r"[^A-Z0-9_]", "_", str(exc).upper())[:120]
            report(number, "BLOCKED | " + code + " | sem alterações nos dados ou checkout.")
        try:
            gh("issue", "close", str(number), "--repo", REPO,
               "--comment", "Ciclo encerrado; consulte o resultado na Issue.")
        except Exception:
            pass


def serve() -> None:
    LOG.mkdir(exist_ok=True, parents=True)
    with LOCK.open("a+") as handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        gh("auth", "status")
        while True:
            try:
                cycle()
            except Exception as exc:
                with (LOG / "agent.log").open("a", encoding="utf-8") as out:
                    out.write("CYCLE_ERROR " + type(exc).__name__ + "\n")
            time.sleep(20)


def main() -> None:
    if not (ROOT / ".git").is_dir():
        raise SystemExit("BLOCKED: diretório Codespaces não localizado")
    LOG.mkdir(exist_ok=True, parents=True)
    if "--ensure" in sys.argv:
        with (LOG / "agent.log").open("a", encoding="utf-8") as output:
            subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--serve"],
                             cwd=ROOT, stdin=subprocess.DEVNULL, stdout=output,
                             stderr=subprocess.STDOUT, close_fds=True,
                             start_new_session=True)
    elif "--serve" in sys.argv:
        serve()
    else:
        print(diagnose())


if __name__ == "__main__":
    main()
