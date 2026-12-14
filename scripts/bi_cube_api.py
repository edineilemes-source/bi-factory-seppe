"""Rotas HTTP do cubo genérico (Modelagem -> Editor Visual).

GET  /api/cube-packs                                   pacotes de domínio disponíveis
GET  /api/cubes?approved=1                             cubos de todos os projetos
GET  /api/projects/<pid>/cubes                         cubos do projeto
POST /api/projects/<pid>/cubes?name=&pack=&file=       corpo: CSV bruto (application/octet-stream ou text/csv)
GET  /api/projects/<pid>/cubes/<cid>                   manifesto
POST /api/projects/<pid>/cubes/<cid>/build             {"mapping":[...]} (opcional) -> status proposta
POST /api/projects/<pid>/cubes/<cid>/approve           {"confirm":true,"by":"nome"} -> status aprovado
POST /api/projects/<pid>/cubes/<cid>/query             {"dimensions":[],"measures":[],"filters":{},"limit":100}
GET  /api/projects/<pid>/cubes/<cid>/editor-rows       base do Editor Visual (somente cubo aprovado)
"""
from __future__ import annotations

import json
import logging
import sys
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core import cube  # noqa: E402

MAX_CSV = 100 * 1024 * 1024
MAX_JSON = 2 * 1024 * 1024


def _json_body(handler) -> dict:
    size = int(handler.headers.get("Content-Length") or 0)
    if size == 0:
        return {}
    if not 0 < size <= MAX_JSON:
        raise ValueError("Requisição acima do limite")
    body = json.loads(handler.rfile.read(size))
    if not isinstance(body, dict):
        raise ValueError("Corpo JSON inválido")
    return body


def _projeto_existe(pid: str) -> None:
    import bi_factory_projects as projects
    projects.get(pid)


def dispatch(handler, method: str) -> bool:
    url = urlsplit(handler.path)
    parts = url.path.strip("/").split("/")
    qs = parse_qs(url.query)
    eh_cubo = (parts[:2] == ["api", "cubes"] or parts[:2] == ["api", "cube-packs"] or
               (len(parts) >= 4 and parts[:2] == ["api", "projects"] and parts[3] == "cubes"))
    if not eh_cubo:
        return False
    send = handler._analytics_send
    try:
        if parts == ["api", "cube-packs"] and method == "GET":
            send({"packs": cube.packs.listar()})
        elif parts == ["api", "cubes"] and method == "GET":
            send({"cubes": cube.listar(somente_aprovados=qs.get("approved", ["0"])[0] == "1")})
        elif len(parts) == 4:
            pid = parts[2]
            if method == "GET":
                send({"cubes": cube.listar(pid)})
            elif method == "POST":
                _projeto_existe(pid)
                size = int(handler.headers.get("Content-Length") or 0)
                if not 0 < size <= MAX_CSV:
                    handler.close_connection = True
                    send({"error": "Arquivo vazio ou acima de 100 MB"}, 413)
                    return True
                raw = handler.rfile.read(size)
                if len(raw) != size:
                    raise ValueError("Envio incompleto")
                man = cube.propor_cubo(pid, qs.get("name", [""])[0], qs.get("file", ["dados.csv"])[0],
                                       raw, qs.get("pack", [None])[0])
                send(man, 201)
            else:
                send({"error": "Método não permitido"}, 405)
        elif len(parts) == 5 and method == "GET":
            send(cube.carregar(parts[2], parts[4]))
        elif len(parts) == 6:
            pid, cid, acao = parts[2], parts[4], parts[5]
            if acao == "editor-rows" and method == "GET":
                send(cube.linhas_editor(pid, cid))
            elif method != "POST":
                send({"error": "Método não permitido"}, 405)
            elif acao == "build":
                body = _json_body(handler)
                send(cube.construir(pid, cid, body.get("mapping")))
            elif acao == "approve":
                body = _json_body(handler)
                if body.get("confirm") is not True:
                    raise ValueError("Aprovação exige confirmação explícita")
                send(cube.aprovar(pid, cid, str(body.get("by") or "")))
            elif acao == "query":
                b = _json_body(handler)
                send(cube.consultar(pid, cid, b.get("dimensions"), b.get("measures"), b.get("filters"),
                                    int(b.get("limit") or 1000), b.get("order_by"), bool(b.get("desc", True))))
            else:
                send({"error": "Rota de cubo inexistente"}, 404)
        else:
            send({"error": "Rota de cubo inexistente"}, 404)
    except PermissionError as err:
        send({"error": str(err)}, 409)
    except KeyError as err:
        send({"error": str(err).strip("'")}, 404)
    except (ValueError, TypeError, OSError, json.JSONDecodeError) as err:
        send({"error": str(err)}, 400)
    except Exception:
        logging.exception("Falha no módulo de cubos")
        send({"error": "Erro interno no módulo de cubos"}, 500)
    return True
