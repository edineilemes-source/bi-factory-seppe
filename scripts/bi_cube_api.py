"""Rotas HTTP do cubo genérico (Modelagem -> Editor Visual).

GET  /api/cube-packs                                   pacotes de domínio disponíveis
GET  /api/cubes?approved=1                             cubos de todos os projetos
GET  /api/projects/<pid>/cubes                         cubos do projeto
POST /api/projects/<pid>/cubes?name=&pack=&file=&sheet=  corpo: CSV/XLSX bruto (application/octet-stream)
POST /api/projects/<pid>/cubes/from-source             {"analysis_id","name","pack","sheet"} usa a fonte já cadastrada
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


# Papel confirmado no dicionário semântico -> papel no cubo.
PAPEL_DO_DICIONARIO = {"measure": "medida", "date": "tempo", "category": "dimensao", "code": "dimensao",
                       "description": "dimensao", "boolean": "dimensao", "time_component": "dimensao"}


def _norm_col(v: str) -> str:
    return " ".join(str(v).split()).casefold()


def aplicar_decisoes(manifesto: dict, itens: list[dict]) -> int:
    """Usa as decisões confirmadas no dicionário semântico (papel e significado)
    como ponto de partida da proposta. Não aprova nada; o usuário ainda revisa."""
    por_nome = {_norm_col(i["name"]): i["decision"] for i in itens if i.get("decision")}
    n = 0
    for m in manifesto["mapping"]:
        d = por_nome.get(_norm_col(m["coluna"]))
        if not d:
            continue
        papel = PAPEL_DO_DICIONARIO.get(d.get("role"))
        if d.get("role") == "identifier":
            papel = m["papel"] if m["papel"] == "chave" else "degenerada"
        if papel:
            m["papel"] = papel
            m["editor"] = papel in ("dimensao", "tempo") and bool(m.get("editor", True))
        ev = d.get("document_evidence") or {}
        fonte = f" ({ev.get('title')}, p. {ev.get('page')})" if ev else ""
        m["confianca"] = 100
        m["motivo"] = ("confirmado no dicionário: " + str(d.get("meaning") or "") + fonte)[:200]
        n += 1
    return n


def de_fonte(pid: str, body: dict) -> dict:
    """Cria a proposta de cubo a partir de uma fonte já cadastrada no projeto,
    sem novo envio: usa o original preservado pela análise e as decisões do dicionário."""
    import bi_domain_field_semantics as fs
    import bi_factory_analytics_adapter as analytics
    import bi_knowledge_domains as dom
    aid = analytics._validated_id(body.get("analysis_id"))
    reg = dom.load(pid)
    fonte = dom.source_for(reg, aid)
    pasta = analytics.RAW_DIRECTORY / aid
    original = pasta / Path(fonte["name"]).name
    if original.is_symlink() or not original.is_file() or original.parent.resolve() != pasta.resolve():
        raise ValueError("O original desta fonte não está preservado no servidor; envie o arquivo novamente.")
    assunto = next((d.get("subject") or d.get("name") for d in reg.get("domains", []) if d["id"] == fonte["domain_id"]), "")
    nome = str(body.get("name") or "").strip() or (assunto + " — " + Path(fonte["name"]).stem).strip(" —")
    man = cube.propor_cubo(pid, nome, fonte["name"], original.read_bytes(), body.get("pack") or None,
                           body.get("sheet") or None, {"analysis_id": aid, "domain_id": fonte["domain_id"]})
    try:
        p, _d, fields, records, memoria = fs.inputs(pid, aid)
        itens = fs.assemble(fields, records, p._read(memoria, {}))
    except (ValueError, KeyError, OSError):
        itens = []
    n = aplicar_decisoes(man, itens)
    if n:
        man["dictionary_decisions"] = n
        from core.cube import builder
        builder._gravar_json(builder.pasta(pid, man["id"]) / "manifest.json", man)
    return man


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
                                       raw, qs.get("pack", [None])[0], qs.get("sheet", [None])[0])
                send(man, 201)
            else:
                send({"error": "Método não permitido"}, 405)
        elif len(parts) == 5 and parts[4] == "from-source" and method == "POST":
            _projeto_existe(parts[2])
            send(de_fonte(parts[2], _json_body(handler)), 201)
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
