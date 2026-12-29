"""Read-only bridge for the first React BI Factory migration slice.

Run: python -u scripts/serve_bi_factory_api.py --port 8505
Does not mutate project data, publications or the Streamlit installation.
"""
from __future__ import annotations

import argparse
import csv
import json
import bi_factory_analytics_adapter as analytics
import bi_factory_projects as projects
import bi_knowledge_official as knowledge_official
import bi_knowledge_library as knowledge_library
import bi_knowledge_memory as knowledge_memory
import bi_knowledge_async as knowledge_async
from urllib.parse import urlsplit,parse_qs
from bi_factory_catalog import OPERATIONS, read as catalog_read, COMPONENTS as SHARED_COMPONENTS
from http.server import ThreadingHTTPServer
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "prototypes" / "editor-visual"))
import server as visual_editor_server

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "storage/information_products/registry.json"
FOLDERS = ROOT / "storage/information_products/folders.json"
RREO = ROOT / "storage/official/siconfi/rreo"
PUBLISHED = ROOT / "storage/dashboard_projects/published.json"
PRODUCT_FILES = ROOT / "storage/dashboard_projects/products"
FISCAL_REPORT = ROOT / "storage/reports/official_fiscal/rreo-2025-dashboard.json"
FISCAL_STUDIO_CSV = ROOT / "storage/reports/official_fiscal/rreo-2025-dashboard.csv"


def load_list(path: Path) -> list:
    if not path.is_file():
        return []
    value = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(value, list):
        raise ValueError(f"Esperada lista em {path.name}")
    return value


def all_products() -> list[dict]:
    products = load_list(REGISTRY)
    known = {str(item.get("id")) for item in products}
    if PUBLISHED.is_file():
        legacy = json.loads(PUBLISHED.read_text(encoding="utf-8"))
        products.append({"id": "legacy-published", "name": legacy.get("name", "Painel legado publicado"),
                         "type": "Painel", "code": "LEGADO", "folder_id": None,
                         "status": "Publicado", "source": "published.json"})
    if PRODUCT_FILES.is_dir():
        for path in sorted(PRODUCT_FILES.glob("*.json")):
            if path.stem not in known:
                try:
                    doc = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                products.append({"id": path.stem, "name": doc.get("name", path.stem),
                                 "type": "Painel", "code": "SEM CADASTRO", "folder_id": None,
                                 "status": "Projeto recuperado", "source": "products/" + path.name})
    return products


def product_components() -> dict:
    result = {}
    paths = [(path.stem, path) for path in sorted(PRODUCT_FILES.glob("*.json"))] if PRODUCT_FILES.is_dir() else []
    if PUBLISHED.is_file():
        paths.append(("legacy-published", PUBLISHED))
    for identifier, path in paths:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            components = []
            for page_index, page in enumerate(doc.get("pages", [])):
                for index, item in enumerate(page.get("components", [])):
                    if not isinstance(item, dict):
                        continue
                    components.append({
                        "id": str(item.get("id") or f"{page_index}-{index}"),
                        "name": str(item.get("title") or item.get("name") or item.get("label") or f"Componente {index + 1}"),
                        "type": str(item.get("type") or item.get("kind") or "Objeto"),
                        "page": str(page.get("name") or page.get("title") or f"Página {page_index + 1}"),
                        "library_component_id": item.get("library_component_id"),
                        "library_version": item.get("library_version"),
                    })
            result[identifier] = components
        except (OSError, ValueError, TypeError):
            result[identifier] = []
    return result


def inventory() -> dict:
    registered = load_list(REGISTRY)
    published = json.loads(PUBLISHED.read_text(encoding="utf-8")) if PUBLISHED.is_file() else {}
    project_files = sorted(PRODUCT_FILES.glob("*.json")) if PRODUCT_FILES.is_dir() else []
    items = []
    for path in project_files:
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
            count = sum(len(page.get("components", [])) for page in doc.get("pages", []))
            items.append({"id": path.stem, "name": doc.get("name", path.stem), "components": count,
                          "registered": any(p.get("id") == path.stem for p in registered)})
        except (OSError, ValueError, TypeError):
            items.append({"id": path.stem, "error": "Arquivo inválido"})
    return {"registered_products": len(registered), "saved_dashboard_files": len(project_files),
            "saved_dashboards": items, "legacy_published": bool(published),
            "legacy_components": sum(len(page.get("components", [])) for page in published.get("pages", [])),
            "note": "Objetos cadastrados, componentes e painéis publicados são conjuntos distintos."}


def overview() -> dict:
    return {
        "project": {"id": "pmcg-financas-publicas", "name": "PMCG — Finanças Públicas", "years": [2022, 2023, 2024, 2025, 2026]},
        "products": all_products(),
        "inventory": inventory(),
        "components_by_product": product_components(),
        "shared_components": catalog_read(SHARED_COMPONENTS),
        "free_canvases": {path.stem: json.loads(path.read_text(encoding="utf-8")).get("free_canvas") for path in PRODUCT_FILES.glob("*.json") if path.is_file()} if PRODUCT_FILES.is_dir() else {},
        "product_canvases": {path.stem: json.loads(path.read_text(encoding="utf-8")).get("studio_items", []) for path in PRODUCT_FILES.glob("*.json")} if PRODUCT_FILES.is_dir() else {},
        "folders": load_list(FOLDERS),
        "fiscal": {"source": "STN/SICONFI", "years": [
            {"year": year, "files": len(list((RREO / str(year)).rglob("*.json")))}
            for year in range(2022, 2027)
        ]},
    }


class Handler(visual_editor_server.Handler):
    def _projects_dispatch(self, method):
        # BI_CUBE_GENERIC_V1 — cubos por projeto (Modelagem -> Editor Visual)
        import bi_cube_api
        if bi_cube_api.dispatch(self, method):
            return True
        # BI_TEACH_V1 — ensinar o assunto (dados + conhecimento + catálogo)
        import bi_teach_api
        if bi_teach_api.dispatch(self, method):
            return True
        # BI_EXCLUSAO_V1 — excluir planilha/assunto/cubo com a cadeia; lixeira do projeto
        import bi_exclusao
        if bi_exclusao.dispatch(self, method):
            return True
        # BI_COMPILER_INTEGRATED_V1
        # BI_INTELLIGENCE_APPLICATION_V1
        import bi_knowledge_upload
        if bi_knowledge_upload.dispatch(self, method):
            return True
        import bi_knowledge_visual
        if bi_knowledge_visual.dispatch(self, method):
            return True
        import bi_intelligence_application
        if bi_intelligence_application.dispatch(self, method):
            return True
        import bi_knowledge_integrated
        if bi_knowledge_integrated.dispatch(self, method):
            return True
        # BI_MEMORY_COMPAT_HOOK_V1 — somente endpoints do Conhecimento
        # BI_KNOWLEDGE_ASYNC_DISPATCH_V3
        if knowledge_async.dispatch_request(self, method):
            return True
        if method in ("GET", "POST"):
            parts = self.path.split("?")[0].strip("/").split("/")
            if (len(parts) == 4 and parts[:2] == ["api", "projects"] and
                parts[3] in ("knowledge-memory", "index-knowledge", "knowledge-context", "ask-knowledge")):
                try:
                    import bi_knowledge_memory as knowledge_memory
                    if method == "GET" and parts[3] == "knowledge-memory":
                        response = knowledge_memory.memory_status(parts[2])
                    elif method == "POST":
                        size = int(self.headers.get("Content-Length") or "0")
                        if not 0 < size <= 16384:
                            raise ValueError("Requisição de conhecimento inválida")
                        body = json.loads(self.rfile.read(size))
                        if not isinstance(body, dict) or body.get("project_id") != parts[2]:
                            raise ValueError("Projeto inconsistente")
                        if parts[3] == "index-knowledge":
                            response = knowledge_memory.index_project(body)
                        elif parts[3] == "knowledge-context":
                            response = knowledge_memory.resolve_context(body)
                        elif parts[3] == "ask-knowledge":
                            response = knowledge_memory.ask_question(body)
                        else:
                            raise ValueError("Operação de conhecimento desconhecida")
                    else:
                        self._analytics_send({"error": "Método não permitido"}, 405)
                        return True
                    self._analytics_send(response)
                except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as err:
                    self._analytics_send({"error": str(err)}, 400)
                except Exception:
                    import logging
                    logging.exception("Falha no módulo de memória documental")
                    self._analytics_send({"error": "Erro interno no conhecimento"}, 500)
                return True
        path = self.path.split("?")[0]
        if path != "/api/projects" and not path.startswith("/api/projects/"):
            return False
        try:
            parts = path.strip("/").split("/")
            if method=="POST" and len(parts)==4 and parts[3]=="documents" and self.headers.get("Content-Type","").split(";")[0].strip().lower()=="application/octet-stream":
                from urllib.parse import unquote
                size=int(self.headers.get("Content-Length") or 0)
                if not 0<size<=projects.MAX_SOURCE:
                    self.close_connection=True
                    self._analytics_send({"error":"Arquivo vazio ou acima de 100 MB"},413)
                    return True
                metadata=self.headers.get("X-Document-Metadata","")
                if not metadata or len(metadata)>12000:raise ValueError("Metadados de documento inválidos")
                data=json.loads(unquote(metadata,errors="strict"))
                if not isinstance(data,dict) or data.get("project_id")!=parts[2]:raise ValueError("Projeto inconsistente")
                projects.get(parts[2])
                raw=self.rfile.read(size)
                if len(raw)!=size:raise ValueError("Envio incompleto")
                result=projects.upload_bytes(data,raw,reuse=True)
            elif method == "GET":
                if len(parts) == 2:
                    result = {"projects": projects.projects()}
                elif len(parts) == 3:
                    result = projects.get(parts[2])
                elif len(parts) == 4 and parts[3] == "knowledge":
                    result = projects.summary(parts[2])
                elif len(parts) == 4 and parts[3] == "library":
                    result = knowledge_library.list_library(parts[2])
                elif len(parts) == 4 and parts[3] == "concepts":
                    q=parse_qs(urlsplit(self.path).query)
                    result=knowledge_library.query_concepts(parts[2],
                        q.get("query",[""])[0],q.get("limit",[8])[0])
                elif len(parts) == 4 and parts[3] == "knowledge-memory":
                    result=knowledge_memory.memory_status(parts[2])
                elif len(parts) == 5 and parts[3] == "discovery":
                    projects.get(parts[2])
                    identifier=parts[4]
                    if not __import__("re").fullmatch(r"[0-9a-f]{32}",identifier):
                        raise ValueError("Identificador de pesquisa inválido")
                    target=projects.DIR / parts[2] / "discoveries" / (identifier + ".json")
                    result=projects._read(target,None)
                    if result is None or result.get("project_id") != parts[2]:
                        raise ValueError("Pesquisa não encontrada neste projeto")
                elif len(parts) == 6 and parts[3] == "documents" and parts[5] in ("download","view"):
                    data,document=knowledge_library.read_document_bytes(parts[2],parts[4])
                    from bi_knowledge_readers import extension
                    ext=extension(document)
                    mime={".pdf":"application/pdf",".png":"image/png",".jpg":"image/jpeg",".jpeg":"image/jpeg",".webp":"image/webp",".txt":"text/plain",".csv":"text/plain",".json":"application/json",".xml":"text/plain",".docx":"application/vnd.openxmlformats-officedocument.wordprocessingml.document",".xlsx":"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}[ext]
                    self.send_response(200)
                    self.send_header("Content-Type",mime)
                    disposition="inline" if parts[5]=="view" and ext in (".pdf",".png",".jpg",".jpeg",".webp",".txt") else "attachment"
                    self.send_header("Content-Disposition",disposition+'; filename="documento'+ext+'"')
                    self.send_header("X-Content-Type-Options","nosniff")
                    self.send_header("Content-Security-Policy","default-src 'none'; sandbox")
                    self.send_header("Cache-Control","private, no-store")
                    self.send_header("Content-Length",str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return True
                else:
                    self._analytics_send({"error": "Rota não encontrada"}, 404)
                    return True
            elif method in ("POST", "PATCH"):
                size = int(self.headers.get("Content-Length") or 0)
                if size < 1 or size > 17 * 1024 * 1024:
                    raise ValueError("Tamanho de requisição inválido")
                data = json.loads(self.rfile.read(size))
                if method == "POST" and len(parts) == 2:
                    result = projects.create(data)
                elif method == "PATCH" and len(parts) == 3:
                    result = projects.update(parts[2], data)
                elif method == "POST" and len(parts) == 4 and parts[3] == "research":
                    if data.get("project_id") != parts[2]:
                        raise ValueError("Projeto inconsistente")
                    result = projects.research(data)
                elif method == "POST" and len(parts) == 4 and parts[3] == "discover":
                    if data.get("project_id") != parts[2]:
                        raise ValueError("Projeto inconsistente")
                    result = knowledge_official.discover_for_project(data)
                elif method == "POST" and len(parts) == 4 and parts[3] == "interpret":
                    if data.get("project_id")!=parts[2]:raise ValueError("Projeto inconsistente")
                    result=knowledge_library.interpret_for_model(data)
                elif method == "POST" and len(parts) == 4 and parts[3] == "read-documents":
                    if data.get("project_id")!=parts[2]:raise ValueError("Projeto inconsistente")
                    result=knowledge_library.read_selected(data)
                elif method == "POST" and len(parts) == 4 and parts[3] == "index-knowledge":
                    if data.get("project_id")!=parts[2]:raise ValueError("Projeto inconsistente")
                    result=knowledge_memory.index_project(data)
                elif method == "POST" and len(parts) == 4 and parts[3] == "knowledge-context":
                    if data.get("project_id")!=parts[2]:raise ValueError("Projeto inconsistente")
                    result=knowledge_memory.resolve_context(data)
                elif method == "POST" and len(parts) == 6 and parts[3] == "documents" and parts[5]=="delete":
                    if data.get("project_id")!=parts[2] or data.get("confirmed") is not True:
                        raise ValueError("Confirme a exclusão no projeto correto")
                    result=knowledge_library.delete_document(parts[2],parts[4])
                elif method == "POST" and len(parts) == 6 and parts[3] == "documents" and parts[5]=="restore":
                    if data.get("project_id")!=parts[2]:raise ValueError("Projeto inconsistente")
                    result=knowledge_library.restore_document(parts[2],parts[4])
                elif method == "POST" and len(parts) == 4 and parts[3] == "auto-download":
                    if data.get("project_id") != parts[2]:
                        raise ValueError("Projeto inconsistente")
                    result=knowledge_official.auto_download_for_project(data)
                elif method == "POST" and len(parts) == 4 and parts[3] == "approve":
                    if data.get("project_id") != parts[2]:
                        raise ValueError("Projeto inconsistente")
                    result = knowledge_official.approve_for_project(data)
                elif method == "POST" and len(parts) == 4 and parts[3] == "documents":
                    if data.get("project_id") != parts[2]:
                        raise ValueError("Projeto inconsistente")
                    result = projects.upload(data)
                else:
                    self._analytics_send({"error": "Operação não encontrada"}, 404)
                    return True
            elif method=="DELETE":
                if len(parts)==5 and parts[3]=="documents":
                    result=knowledge_library.delete_document(parts[2],parts[4])
                else:
                    self._analytics_send({"error":"Documento inexistente"},404)
                    return True
            else:
                self._analytics_send({"error": "Método não permitido"}, 405)
                return True
            # BI_COMPILER_AUTO_DOCUMENTS_V1
            if method == "POST" and len(parts) >= 4 and parts[3] in ("documents","auto-download","index-knowledge","approve","read-documents"):
                bi_knowledge_integrated.notify_documents(parts[2])
            self._analytics_send(result, 201 if method == "POST" else 200)
        except (ValueError, KeyError, TypeError, OSError, json.JSONDecodeError) as error:
            self._analytics_send({"error": str(error)}, 400)
        except Exception:
            import logging
            logging.exception("Falha no módulo de projetos")
            self._analytics_send({"error": "Erro interno no módulo de projetos"}, 500)
        return True

    def _analytics_send(self, result, status=200):
        payload = json.dumps(result, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def _analytics_dispatch(self, method):
        route = self.path.split("?")[0]
        if not route.startswith("/api/analytics/"):
            return False
        try:
            if method == "GET":
                if route == "/api/analytics/capabilities":
                    result = analytics.capabilities()
                elif route.startswith("/api/analytics/analysis/"):
                    result = analytics.get(route.removeprefix("/api/analytics/analysis/"))
                else:
                    self._analytics_send({"error":"Rota analítica inexistente"},404)
                    return True
            elif method == "POST":
                length = int(self.headers.get("Content-Length", "0"))
                # Encoded 8 MB payload + JSON overhead.
                if length <= 0 or length > 12 * 1024 * 1024:
                    raise ValueError("Requisição maior que o limite permitido")
                body = json.loads(self.rfile.read(length))
                if route == "/api/analytics/upload":
                    result = analytics.upload(body)
                elif route == "/api/analytics/answer":
                    result = analytics.answer(body)
                else:
                    self._analytics_send({"error":"Rota analítica inexistente"},404)
                    return True
            else:
                self._analytics_send({"error":"Método inválido"},405)
                return True
            self._analytics_send(result,201 if route == "/api/analytics/upload" else 200)
        except (ValueError, TypeError, KeyError, OSError, json.JSONDecodeError) as error:
            self._analytics_send({"error":str(error)},400)
        except Exception:
            import logging
            logging.exception("Falha inesperada na API analítica")
            self._analytics_send({"error":"Falha interna na análise. Consulte os logs do servidor."},500)
        return True
    def do_POST(self) -> None:
        if self._projects_dispatch("POST"):
            return
        if self._analytics_dispatch("POST"):
            return
        route = self.path.split("?")[0]
        if route == "/api/products":
            self._route("POST")
            return
        operation = route.removeprefix("/api/create/")
        if not route.startswith("/api/create/") or operation not in OPERATIONS:
            self.send_error(404, "Operação não encontrada")
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > 20 * 1024 * 1024:
                raise ValueError("Tamanho de requisição inválido")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("Corpo inválido")
            result = OPERATIONS[operation](data)
            payload = json.dumps({"ok": True, "item": result}, ensure_ascii=False).encode("utf-8")
            status = 201
        except (ValueError, TypeError, OSError, KeyError) as error:
            payload = json.dumps({"error": str(error)}, ensure_ascii=False).encode("utf-8")
            status = 400
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self) -> None:
        # BI-FACTORY-UNIFICADO-20261201: catálogo somente leitura.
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
        if self._projects_dispatch("GET"):
            return
        if self._analytics_dispatch("GET"):
            return
        route = self.path.split("?")[0]
        if route == "/echarts-studio.html":
            return super().do_GET()
        if route.startswith("/visual-editor/"):
            self.path = "/" + route.removeprefix("/visual-editor/")
            return super().do_GET()
        if route in ("/api/fiscal","/api/products","/api/visual-8507/lab-draft") or route.startswith("/api/products/"):
            self._route("GET")
            return
        if route not in ("/api/overview", "/api/fiscal-preview", "/api/studio-fiscal"):
            self.send_error(404, "Rota não encontrada")
            return
        try:
            if route == "/api/studio-fiscal":
                if not FISCAL_STUDIO_CSV.is_file():
                    result = {"rows": [], "error": "Dataset fiscal CSV não encontrado"}
                else:
                    with FISCAL_STUDIO_CSV.open(encoding="utf-8-sig", newline="") as source:
                        result = {"rows": list(csv.DictReader(source))}
            elif route == "/api/fiscal-preview":
                rows = load_list(FISCAL_REPORT)
                result = {"source": "STN/SICONFI · RREO Anexo 01", "rows": rows, "available": FISCAL_REPORT.is_file()}
            else:
                result = overview()
            payload = json.dumps(result, ensure_ascii=False).encode("utf-8")
        except (OSError, ValueError, TypeError) as error:
            payload = json.dumps({"error": str(error)}, ensure_ascii=False).encode("utf-8")
            self.send_response(500)
        else:
            self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)
        return

    def do_PATCH(self) -> None:
        if self._projects_dispatch("PATCH"):
            return
        if self.path.startswith("/api/products/"):
            self._route("PATCH")
        else:
            self.send_error(404, "Rota não encontrada")

    def do_DELETE(self) -> None:
        if self._projects_dispatch("DELETE"):
            return
        self.send_error(404,"Rota não encontrada")

    def do_PUT(self) -> None:
        if self.path.startswith("/api/products/"):
            self._route("PUT")
        else:
            self.send_error(404, "Rota não encontrada")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8505)
    args = parser.parse_args()
    server = ThreadingHTTPServer(("0.0.0.0", args.port), Handler)
    print(f"BI Factory API em http://0.0.0.0:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
