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
import socket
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
TITLES = {f"[BI-BRIDGE] {x}": x for x in ("DIAGNOSTICO", "VALIDAR", "ABRIR", "PREVIEW", "CONCILIAR", "CANDIDATO", "INTEGRAR")}
PROFILES = frozenset(("basic", "knowledge", "ui", "full"))
BRANCH = re.compile(r"(?:feat|fix|homolog|test|codespace-working)(?:/[A-Za-z0-9._/-]+)?\Z")
SHA = re.compile(r"[0-9a-f]{40}\Z")
STATE = ROOT / ".git/bi-bridge-v2-processed.json"
LOCK = ROOT / ".git/bi-bridge-v2.lock"
LOG = Path("/tmp/bi-factory-bridge-v2")
PREVIEW_PORT = 8520
CANDIDATE_PORT = 8521
PREVIEW_TTL = 1800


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



def launch_preview(request: dict, number: int) -> str:
    """Vite build em snapshot isolado; servidor sintético nunca acessa API 8505."""
    branch, sha, profile = (request[k] for k in ("branch", "commit", "profile"))
    if profile != "ui":
        raise RuntimeError("PREVIEW_REQUER_PERFIL_UI")
    log = LOG / ("preview-issue-" + str(number) + ".log")
    verify(branch, sha, log)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if sock.connect_ex(("127.0.0.1", PREVIEW_PORT)) == 0:
            raise RuntimeError("PORTA_8520_JA_OCUPADA")
    server_file = Path(__file__).with_name("preview_server.py")
    if not server_file.is_file():
        raise RuntimeError("SERVIDOR_PREVIEW_AINDA_NAO_INSTALADO")
    base = ROOT / ".git/bi-factory-bridge-v2/previews"
    base.mkdir(parents=True, exist_ok=True, mode=0o700)
    temporary = Path(tempfile.mkdtemp(prefix=f"issue-{number}-", dir=base))
    started = False
    try:
        snapshot = temporary / "snapshot"
        snapshot.mkdir()
        archive_snapshot(sha, snapshot)
        web = snapshot / "web/bi_factory"
        if not (web / "package-lock.json").is_file():
            raise RuntimeError("LOCKFILE_AUSENTE")
        command(["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"], web, 240, log)
        command(["npm", "run", "build"], web, 180, log)
        dist = web / "dist"
        if not (dist / "index.html").is_file():
            raise RuntimeError("VITE_DIST_AUSENTE")
        with log.open("a", encoding="utf-8") as output:
            proc = subprocess.Popen(
                [sys.executable, str(server_file), "--dist", str(dist),
                 "--port", str(PREVIEW_PORT), "--issue", str(number),
                 "--sha", sha, "--ttl", str(PREVIEW_TTL)],
                cwd=ROOT, stdin=subprocess.DEVNULL, stdout=output,
                stderr=subprocess.STDOUT, start_new_session=True)
        for _ in range(50):
            if proc.poll() is not None:
                break
            try:
                with urlopen(f"http://127.0.0.1:{PREVIEW_PORT}/__preview_health",
                             timeout=2) as response:
                    healthy = json.loads(response.read(3000))
                if (healthy.get("status") == "PREVIEW_READY" and
                        healthy.get("issue") == number and healthy.get("sha") == sha and
                        healthy.get("mode") == "synthetic-readonly"):
                    started = True
                    break
            except (URLError, OSError, TimeoutError, ValueError):
                pass
            time.sleep(.2)
        if not started:
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGTERM)
                try: proc.wait(timeout=6)
                except subprocess.TimeoutExpired: os.killpg(proc.pid, signal.SIGKILL)
            raise RuntimeError("PREVIEW_NAO_INICIOU_OU_PORTA_OCUPADA")
        return ("PREVIEW_READY | issue=" + str(number) + " | commit=" + sha +
                " | porta=" + str(PREVIEW_PORT) + " | duracao=30_min | "
                "DADOS_SINTETICOS | SOMENTE_LEITURA | SEM_PROXY_API_8505 | "
                "checkout_8505_8506_e_storage_preservados | "
                "Abra a porta 8520 como PRIVATE no painel Ports do Codespaces.")
    finally:
        if not started:
            import shutil
            shutil.rmtree(temporary, ignore_errors=True)


def launch_local_candidate(request: dict, number: int) -> str:
    """Build da árvore local PERSONALIZADA + duas adições remotas, só em .git."""
    if request["profile"] != "ui":
        raise RuntimeError("CANDIDATO_REQUER_PERFIL_UI")
    branch, sha = request["branch"], request["commit"]
    log = LOG / ("candidate-issue-" + str(number) + ".log")
    verify(branch, sha, log)
    local_branch = subprocess.run(
        ["git","branch","--show-current"], cwd=ROOT, capture_output=True,
        text=True, check=True, timeout=12).stdout.strip()
    if local_branch != "teste/cadastro-filtros-20261113":
        raise RuntimeError("CHECKOUT_FORA_DA_BRANCH_ESPERADA")
    with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as sock:
        if sock.connect_ex(("127.0.0.1",CANDIDATE_PORT)) == 0:
            raise RuntimeError("PORTA_8521_JA_OCUPADA")
    module = Path(__file__).with_name("local_candidate.py")
    server_file = Path(__file__).with_name("preview_server.py")
    if not module.is_file() or not server_file.is_file():
        raise RuntimeError("MODULO_CANDIDATO_NAO_INSTALADO")
    import importlib.util
    import shutil
    spec=importlib.util.spec_from_file_location("bi_factory_local_candidate",module)
    helper=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(helper)
    base=ROOT/".git/bi-factory-bridge-v2/previews"
    base.mkdir(parents=True,exist_ok=True,mode=0o700)
    work=Path(tempfile.mkdtemp(prefix=f"issue-{number}-",dir=base))
    started=False
    try:
        candidate=work/"snapshot"
        candidate.mkdir()
        copy_result=helper.copy_local(ROOT,candidate)
        with tempfile.TemporaryDirectory(prefix="bi-bridge-remote-") as tmp:
            remote=Path(tmp)/"snapshot"
            remote.mkdir()
            archive_snapshot(sha,remote)
            additions=helper.overlay_additions(remote,ROOT,candidate)
        checks=helper.run_static_checks(candidate,log)
        inventory=helper.integration_inventory(candidate)
        dist=candidate/"web/bi_factory/dist"
        with log.open("a",encoding="utf-8") as output:
            proc=subprocess.Popen(
                [sys.executable,str(server_file),"--dist",str(dist),
                 "--port",str(CANDIDATE_PORT),"--issue",str(number),
                 "--sha",sha,"--ttl",str(PREVIEW_TTL)],
                cwd=ROOT,stdin=subprocess.DEVNULL,stdout=output,
                stderr=subprocess.STDOUT,start_new_session=True)
        for _ in range(60):
            if proc.poll() is not None:break
            try:
                with urlopen(f"http://127.0.0.1:{CANDIDATE_PORT}/__preview_health",timeout=2) as response:
                    healthy=json.loads(response.read(3000))
                if (healthy.get("status")=="PREVIEW_READY" and
                        healthy.get("issue")==number and
                        healthy.get("sha")==sha and
                        healthy.get("kind")=="local-overlay-candidate" and
                        healthy.get("mode")=="synthetic-readonly"):
                    started=True
                    break
            except (URLError,OSError,TimeoutError,ValueError):
                pass
            time.sleep(.2)
        if not started:
            if proc.poll() is None:
                os.killpg(proc.pid,signal.SIGTERM)
            raise RuntimeError("CANDIDATO_PREVIEW_FALHOU")
        bits=" | ".join(k+"="+("sim" if v else "nao")
                        for k,v in inventory.items())
        return ("CANDIDATO_READY | issue="+str(number)+" | sha="+sha+
                " | branch_local="+local_branch+" | porta=8521 | duracao=30_min | "+
                "arquivos_locais_copiados="+str(copy_result["copied"])+
                " | novos_modulos="+str(len(additions["new"]))+
                " | ja_presentes="+str(len(additions["already_local"]))+
                " | PYTHON_SYNTAX,NPM_CI,VITE_BUILD | "+bits+
                " | DADOS_SINTETICOS_SOMENTE_LEITURA | "+
                "SEM_PROXY_8505 | NENHUM_ARQUIVO_LOCAL_MODIFICADO | "+
                "Abra a porta 8521 como PRIVATE em Codespaces; "+
                "candidato nao resolve os 10 conflitos de codigo.")
    finally:
        if not started:
            shutil.rmtree(work,ignore_errors=True)

def integrate_unified(request: dict, number: int) -> str:
    """Integra funções selecionadas sobre personalizações, com backup/rollback."""
    if request["profile"] != "full":
        raise RuntimeError("INTEGRAR_REQUER_PERFIL_FULL")
    if request["branch"] != "feat/ponte-fonte-unica-codespaces-bi-20261130":
        raise RuntimeError("INTEGRAR_RAMO_NAO_AUTORIZADO")
    sha=request["commit"]
    log=LOG/("integrate-issue-"+str(number)+".log")
    verify(request["branch"],sha,log)
    local_branch=subprocess.run(
        ["git","branch","--show-current"],cwd=ROOT,capture_output=True,
        text=True,timeout=12,check=True).stdout.strip()
    if local_branch != "teste/cadastro-filtros-20261113":
        raise RuntimeError("INTEGRAR_CHECKOUT_LOCAL_NAO_ESPERADO")
    module=Path(__file__).with_name("integrate_unified.py")
    if not module.is_file():
        raise RuntimeError("INTEGRADOR_AINDA_NAO_INSTALADO")
    import importlib.util
    spec=importlib.util.spec_from_file_location("bi_factory_integrate_unified",module)
    integrator=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(integrator)
    with tempfile.TemporaryDirectory(prefix="bi-factory-integration-remote-") as temp:
        remote=Path(temp)/"snapshot"
        remote.mkdir()
        archive_snapshot(sha,remote)
        return integrator.integrate(ROOT,remote,number,sha,log)

def reconcile_checkout(request: dict, number: int) -> str:
    """Lê diferenças de código com base no ancestral; não toca no working tree."""
    if request["profile"] != "full":
        raise RuntimeError("CONCILIAR_REQUER_PERFIL_FULL")
    branch, sha = request["branch"], request["commit"]
    log = LOG / ("reconcile-issue-" + str(number) + ".log")
    verify(branch, sha, log)
    module = Path(__file__).with_name("reconcile.py")
    if not module.is_file():
        raise RuntimeError("MODULO_CONCILIACAO_NAO_INSTALADO")
    import importlib.util
    spec = importlib.util.spec_from_file_location("bi_factory_reconcile", module)
    reconcile = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reconcile)
    base_sha = subprocess.run(
        ["git","merge-base","HEAD",sha],cwd=ROOT,capture_output=True,
        text=True,timeout=15,check=True).stdout.strip()
    if not SHA.fullmatch(base_sha):
        raise RuntimeError("ANCESTRAL_COMUM_INVALIDO")
    local_branch = subprocess.run(
        ["git","branch","--show-current"],cwd=ROOT,capture_output=True,
        text=True,timeout=12,check=True).stdout.strip()
    if local_branch != "teste/cadastro-filtros-20261113":
        raise RuntimeError("CHECKOUT_FORA_DA_BRANCH_ESPERADA")
    with tempfile.TemporaryDirectory(prefix="bi-bridge-audit-") as temporary:
        directory=Path(temporary)
        base=directory/"base"
        remote=directory/"remote"
        base.mkdir();remote.mkdir()
        archive_snapshot(base_sha,base)
        archive_snapshot(sha,remote)
        summary=reconcile.audit(base,remote,ROOT)
        summary["merge_simulation"]=reconcile.simulate_three_way_merges(
            base,remote,ROOT,summary)
    return reconcile.public_report(summary,sha,base_sha,local_branch)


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
            elif action == "PREVIEW":
                outcome = launch_preview(parse_request(item.get("body") or ""), number)
            elif action == "CONCILIAR":
                outcome = reconcile_checkout(parse_request(item.get("body") or ""), number)
            elif action == "CANDIDATO":
                outcome = launch_local_candidate(parse_request(item.get("body") or ""), number)
            elif action == "INTEGRAR":
                outcome = integrate_unified(parse_request(item.get("body") or ""), number)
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
