#!/usr/bin/env python3
"""BI Bridge V2: servidor de preview estático com dados sintéticos.

NÃO abre proxy para 8505, NÃO lê storage real, NÃO recebe escritas e expira
automaticamente. Instalar somente pela ponte em .git/bi-factory-bridge-v2/.
"""
from __future__ import annotations

import argparse
import json
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import shutil
import threading
from urllib.parse import unquote, urlsplit

ROOT = Path("/workspaces/bi-factory-seppe")
PREVIEWS = ROOT / ".git/bi-factory-bridge-v2/previews"
PORT = 8520
CANDIDATE_PORT = 8521
TTL_SECONDS = 1800

PROJECT = {
    "id": "pmcg-financas-publicas",
    "name": "AMBIENTE DE TESTE — Finanças Públicas",
    "theme": "DADOS SINTÉTICOS, SEM ACESSO AO AMBIENTE REAL",
    "description": "Preview isolado. Nenhum documento ou produto real é disponibilizado.",
    "scope": "Demonstração de interface",
    "legacy": True, "status": "Prévia",
}
PRODUCTS = [
    {"id": "preview-produto-01", "name": "EXEMPLO — Painel de despesas",
     "code": "DEMO-01", "type": "Painel", "folder_id": None,
     "description": "Amostra visual fictícia. Não representa dados oficiais.",
     "project": PROJECT["name"], "status": "Rascunho"}
]


def fixtures(route: str) -> tuple[int, dict]:
    if route == "/api/overview":
        return 200, {
            "project": PROJECT, "products": PRODUCTS, "folders": [],
            "components": [], "components_by_product": {}, "free_canvases": {},
            "fiscal": {"years": []}, "source": "SOMENTE DADOS SINTÉTICOS"}
    if route == "/api/projects":
        return 200, {"projects": [PROJECT]}
    if route == "/api/products":
        return 200, {"products": PRODUCTS}
    if route in ("/api/fiscal", "/api/fiscal-preview", "/api/fiscal-catalog"):
        return 200, {"rows": [], "years": [], "available": False,
                     "source": "DADOS SINTÉTICOS — NÃO OFICIAIS"}
    if route == "/api/projects/" + PROJECT["id"] + "/library":
        return 200, {"documents": [], "project_id": PROJECT["id"]}
    if route == "/api/projects/" + PROJECT["id"] + "/knowledge-memory":
        return 200, {
            "project_id": PROJECT["id"], "indexed_documents": 0,
            "pending_documents": 0, "indexed_pages": 0, "without_text": 0,
            "pdfs_available": 0,
            "semantic_catalog": {"approved": 0, "drafts": 0, "concepts": []}}
    if route.startswith("/api/products/") and route.endswith(("/layout", "/visual-8507")):
        return 200, {}
    return 404, {"error": "Preview isolado: endpoint indisponível em dados sintéticos."}


class PreviewHandler(SimpleHTTPRequestHandler):
    # Contexto associado ao servidor, nunca a uma pasta do checkout real.
    def __init__(self, *args, directory=None, **kwargs):
        super().__init__(*args, directory=directory, **kwargs)

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self' data:; connect-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; font-src 'self' data:; frame-src 'self'; object-src 'none'; base-uri 'self'")
        super().end_headers()

    def log_message(self, fmt, *args):
        # Logs não podem incluir corpos de requisições ou documentos privados.
        return None

    def _json(self, code: int, obj: dict) -> None:
        result = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-BI-Preview", "SINTETICO-SOMENTE-LEITURA")
        self.send_header("Content-Length", str(len(result)))
        self.end_headers()
        self.wfile.write(result)

    def _readonly(self) -> None:
        self._json(403, {"error": "Preview isolado: nenhuma gravação é permitida."})

    do_POST = _readonly
    do_PATCH = _readonly
    do_PUT = _readonly
    do_DELETE = _readonly

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if not path.startswith("/") or "\\" in path or "//" in path or ".." in path.split("/"):
            return self._json(400, {"error": "Caminho inválido."})
        if path == "/__preview_health":
            return self._json(200, {
                "status": "PREVIEW_READY", "issue": self.server.issue_number,
                "sha": self.server.commit_sha, "mode": "synthetic-readonly",
                "ttl_seconds": TTL_SECONDS, "port": self.server.server_port,
                "kind": "local-overlay-candidate" if self.server.server_port == CANDIDATE_PORT else "remote-preview"})
        if path == "/api" or path.startswith("/api/"):
            code, payload = fixtures(path)
            return self._json(code, payload)
        if path.startswith("/.git/") or path.startswith("/storage/"):
            return self._json(404, {"error": "Arquivo indisponível."})
        if path in ("/", "/index.html"):
            filename = Path(self.directory) / "index.html"
            try:
                page = filename.read_text(encoding="utf-8")
            except OSError:
                return self._json(404, {"error": "Prévia não compilada."})
            caption = ("CANDIDATO LOCAL · CÓDIGO PERSONALIZADO + MÓDULOS NOVOS · DADOS SINTÉTICOS · SOMENTE LEITURA"
                       if self.server.server_port == CANDIDATE_PORT else
                       "PREVIEW ISOLADO · DADOS SINTÉTICOS · SOMENTE LEITURA")
            banner = ('<div style="position:sticky;top:0;z-index:99999;'
                      'background:#44216b;color:#fff;padding:8px 16px;'
                      'font:600 13px Arial,sans-serif;text-align:center">'
                      + caption +
                      '</div>')
            page = page.replace("<body>", "<body>" + banner, 1)
            raw = page.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-BI-Preview", "SINTETICO-SOMENTE-LEITURA")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            return self.wfile.write(raw)
        # Static build assets only; SimpleHTTPRequestHandler serves exclusively
        # the dist directory passed to its constructor, not ROOT or real storage.
        return super().do_GET()


def run(dist: Path, port: int, issue: int, sha: str, ttl: int = TTL_SECONDS):
    dist = dist.resolve()
    base = PREVIEWS.resolve()
    if not dist.is_relative_to(base) or dist.name != "dist":
        raise ValueError("Preview deve estar em snapshot isolado de .git")
    if not (dist / "index.html").is_file():
        raise ValueError("Build Vite ausente")
    if port not in (PORT, CANDIDATE_PORT) or ttl < 60 or ttl > TTL_SECONDS:
        raise ValueError("Porta/TTL fora dos limites permitidos")
    from functools import partial
    server = ThreadingHTTPServer(
        ("0.0.0.0", port), partial(PreviewHandler, directory=str(dist)))
    server.issue_number = issue
    server.commit_sha = sha
    timer = threading.Timer(ttl, server.shutdown)
    timer.daemon = True
    timer.start()
    try:
        server.serve_forever(poll_interval=0.4)
    finally:
        server.server_close()
        timer.cancel()
        # É seguro eliminar apenas o snapshot criado dentro da pasta permitida.
        snap = dist.parents[3]  # issue-ID-.../snapshot/web/bi_factory/dist
        if snap.parent == base and snap.name.startswith("issue-"):
            shutil.rmtree(snap, ignore_errors=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dist", required=True)
    parser.add_argument("--port", required=True, type=int)
    parser.add_argument("--issue", required=True, type=int)
    parser.add_argument("--sha", required=True)
    parser.add_argument("--ttl", type=int, default=TTL_SECONDS)
    opts = parser.parse_args()
    run(Path(opts.dist), opts.port, opts.issue, opts.sha, opts.ttl)
