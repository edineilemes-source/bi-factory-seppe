#!/usr/bin/env python3
"""Diagnostica porta 8506 no Codespaces e corrige apenas bloqueio de Host do Vite.

Comando de uso: git show <ref>:scripts/bi_factory_repair_browser_8506.py | python3 -
Nenhuma alteração na API, banco, storage, produtos, PDFs, layouts ou Editor 8507.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

ROOT = Path("/workspaces/bi-factory-seppe")
VITE_CONFIG = ROOT / "web/bi_factory/vite.config.js"
BACKUPS = ROOT / ".git/bi-factory-bridge-v2/backups"
SERVER = "http://127.0.0.1:8506"
MAX_READ = 1800


def codespace_host(name: str | None) -> str | None:
    if not name or re.fullmatch(r"[a-z0-9][a-z0-9-]{0,128}", name) is None:
        return None
    return name + "-8506.app.github.dev"


def request(path: str, host: str | None = None) -> tuple[int, str]:
    headers = {"Host": host} if host else {}
    req = Request(SERVER + path, headers=headers)
    try:
        with urlopen(req, timeout=4) as response:
            return response.status, response.read(MAX_READ).decode("utf-8", errors="replace")
    except HTTPError as error:
        return error.code, error.read(MAX_READ).decode("utf-8", errors="replace")
    except (OSError, URLError, TimeoutError):
        return 0, ""


def safe_config_bytes() -> tuple[bytes, int]:
    if not ROOT.is_dir() or not (ROOT / ".git").is_dir():
        raise RuntimeError("CHECKOUT_CODESPACES_NAO_LOCALIZADO")
    if not VITE_CONFIG.is_file() or VITE_CONFIG.is_symlink():
        raise RuntimeError("VITE_CONFIG_LOCAL_AUSENTE_OU_LINK")
    if not VITE_CONFIG.resolve().is_relative_to(ROOT.resolve()):
        raise RuntimeError("VITE_CONFIG_FORA_DO_CHECKOUT")
    info = VITE_CONFIG.stat()
    if info.st_size > 200_000:
        raise RuntimeError("VITE_CONFIG_TAMANHO_INVALIDO")
    return VITE_CONFIG.read_bytes(), stat.S_IMODE(info.st_mode)


def patched_config(original: bytes) -> bytes:
    try:
        code = original.decode("utf-8")
    except UnicodeDecodeError as e:
        raise RuntimeError("VITE_CONFIG_NAO_UTF8") from e
    # Só injetar a origem EXATA do Codespaces, nunca wildcard true.
    if "allowedHosts" in code:
        raise RuntimeError("VITE_ALLOWED_HOSTS_JA_CONFIGURADO")
    pattern = r"\bserver\s*:\s*\{"
    matches = list(re.finditer(pattern, code))
    if len(matches) != 1 or "defineConfig" not in code:
        raise RuntimeError("VITE_CONFIG_ESTRUTURA_NAO_RECONHECIDA")
    insert = (
        "allowedHosts: process.env.CODESPACE_NAME "
        "? [process.env.CODESPACE_NAME + '-8506.app.github.dev'] : [], "
    )
    m = matches[0]
    return (code[:m.end()] + insert + code[m.end():]).encode("utf-8")


def write_atomic(path: Path, data: bytes, mode: int) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as handle:
        temp = Path(handle.name)
        handle.write(data)
    try:
        os.chmod(temp, mode)
        os.replace(temp, path)
    finally:
        if temp.exists():
            temp.unlink()


def repair_host(host: str) -> str:
    original, mode = safe_config_bytes()
    modified = patched_config(original)
    backup = BACKUPS / ("vite-host-8506-" + time.strftime("%Y%m%d-%H%M%S"))
    if backup.exists():
        raise RuntimeError("BACKUP_EXISTENTE")
    backup.mkdir(mode=0o700, parents=True)
    (backup / "vite.config.js").write_bytes(original)
    manifest = {
        "reason": "VITE_HOST_FORWARDED_403",
        "old_sha256": hashlib.sha256(original).hexdigest(),
        "new_sha256": hashlib.sha256(modified).hexdigest(),
        "status": "prepared",
    }
    (backup / "manifest.json").write_text(json.dumps(manifest, indent=2))
    # Detectar edição concorrente antes de substituir qualquer byte.
    if VITE_CONFIG.read_bytes() != original:
        raise RuntimeError("VITE_CONFIG_MUDOU_DURANTE_PREPARACAO")
    write_atomic(VITE_CONFIG, modified, mode)
    try:
        for _ in range(24):
            time.sleep(1)
            code, body = request("/", host)
            js_code, _ = request("/src/main.jsx", host)
            if code == 200 and js_code == 200:
                manifest["status"] = "applied"
                (backup / "manifest.json").write_text(json.dumps(manifest, indent=2))
                return ("CORRIGIDO | 8506_HOST_OK | JSX_OK | "
                        "backup=" + str(backup.relative_to(ROOT)))
        raise RuntimeError("VITE_NAO_ACEITOU_HOST_APOS_AJUSTE")
    except BaseException:
        # Sem sobrescrever modificações de terceiro após nosso patch.
        if VITE_CONFIG.read_bytes() == modified:
            write_atomic(VITE_CONFIG, original, mode)
            manifest["status"] = "reverted"
            (backup / "manifest.json").write_text(json.dumps(manifest, indent=2))
        raise


def main() -> int:
    host = codespace_host(os.environ.get("CODESPACE_NAME"))
    local, home = request("/")
    api, _ = request("/api/overview")
    print("BI_FACTORY_NAVEGADOR_DIAGNOSTICO")
    print("8506_LOCAL=" + str(local))
    print("8505_VIA_8506=" + str(api))
    if local != 200:
        print("STATUS=SERVIDOR_LOCAL_INDISPONIVEL")
        print("AÇÃO=Executar scripts/start_bi_factory_codespaces.sh; não foi feita alteração.")
        return 2
    if not host:
        print("STATUS=CODESPACE_NAME_INDISPONIVEL")
        print("AÇÃO=Abrir a URL encaminhada da porta 8506 pelo painel Ports.")
        return 2
    print("URL=https://" + host + "/")
    external, body = request("/", host)
    js, _ = request("/src/main.jsx", host)
    print("8506_COM_HOST_CODESPACES=" + str(external))
    print("8506_JSX=" + str(js))
    if external == 200 and js == 200:
        print("STATUS=APLICACAO_E_HOST_OK")
        print("AÇÃO=Usar Open in Browser na porta 8506; conferir login/permissão Private.")
        return 0
    if external == 403 and (
        "Blocked request" in body or "not allowed" in body.lower()
    ):
        print("STATUS=VITE_REJEITANDO_HOST_CODESPACES")
        print(repair_host(host))
        print("URL=https://" + host + "/")
        return 0
    print("STATUS=FALHA_DIFERENTE_DE_HOST")
    print("AÇÃO=Verificar a URL privada da porta e o acesso no navegador; sem alterações.")
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (RuntimeError, OSError) as error:
        print("BLOCKED:", str(error).splitlines()[0][:160])
        raise SystemExit(1)
