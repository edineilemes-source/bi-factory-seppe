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
POST /api/projects/<pid>/cubes/integrar/sugerir|diagnostico|construir  cubo integrado (dois assuntos pela chave)
POST /api/projects/<pid>/cubes/<cid>/ask               pergunta do gráfico (medidas, eixo, séries, filtros, ordem, top N)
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
            papel = m["papel"] if m["papel"] == "chave" else "dimensao"
            m["parte"] = "codigo"
        elif d.get("role") == "code":
            m["parte"] = "codigo"
        elif d.get("role") in ("category", "description"):
            m["parte"] = "descricao"
        if papel:
            if papel != m["papel"] and m.get("conceito"):
                # o usuário confirmou outro papel: o conceito do pacote não vale para esta coluna
                from core.cube.profile import chave
                m.update(conceito=None, key=chave(m["coluna"]), label=m["coluna"])
            m["papel"] = papel
            m["editor"] = papel in ("dimensao", "tempo")  # a construção retira do editor dimensões com mais de 400 membros
        ev = d.get("document_evidence") or {}
        fonte = f" [{ev.get('title')}, p. {ev.get('page')}]" if ev else ""
        m["confianca"] = 100
        m["motivo"] = ("confirmado no dicionário" + fonte + ": " + str(d.get("meaning") or ""))[:200]
        n += 1
    return n


def _original(analytics, fonte: dict, aid: str) -> Path:
    pasta = analytics.RAW_DIRECTORY / aid
    original = pasta / Path(fonte["name"]).name
    if original.is_symlink() or not original.is_file() or original.parent.resolve() != pasta.resolve():
        raise ValueError(f"O original de {fonte['name']} não está preservado no servidor; envie o arquivo novamente.")
    return original


def _como_csv(nome: str, conteudo: bytes, aba: str | None) -> tuple[list[str], list[list[str]], str | None]:
    import tempfile
    from core.cube.builder import PLANILHA, planilha_para_csv
    from core.cube.profile import ler_tabela
    if Path(nome).suffix.lower() in PLANILHA:
        conteudo, aba = planilha_para_csv(nome, conteudo, aba)
    else:
        aba = None
    with tempfile.NamedTemporaryFile(suffix=".csv") as t:
        t.write(conteudo)
        t.flush()
        cab, linhas = ler_tabela(t.name)
    return cab, linhas, aba


def de_fonte(pid: str, body: dict, tabela: tuple | None = None) -> dict:
    """Cria a proposta de cubo a partir de fontes já cadastradas no projeto, sem novo
    envio: usa os originais preservados pela análise e as decisões do dicionário.
    Várias fontes (ex.: 2021-2023 e 2024-2026) são empilhadas quando têm as mesmas colunas.
    tabela = (colunas, linhas, planilhas) já composta pelas cargas do assunto (ver bi_atualizar)."""
    import csv
    import hashlib
    import io
    import bi_domain_field_semantics as fs
    import bi_factory_analytics_adapter as analytics
    import bi_knowledge_domains as dom
    ids = body.get("analysis_ids") or [body.get("analysis_id")]
    if not isinstance(ids, list) or not 1 <= len(ids) <= (20 if tabela is None else 10_000):
        raise ValueError("Informe de 1 a 20 fontes")
    ids = list(dict.fromkeys(analytics._validated_id(a) for a in ids))
    reg = dom.load(pid)
    fontes = [dom.source_for(reg, a) for a in ids]
    cab0, todas, origem = None, [], []
    if tabela is not None:
        cab0, todas, origem = tabela
    for aid, fonte in zip(ids, fontes) if tabela is None else ():
        original = _original(analytics, fonte, aid)
        raw = original.read_bytes()
        cab, linhas, aba = _como_csv(fonte["name"], raw, body.get("sheet") or None)
        if cab0 is None:
            cab0 = cab
        elif [_norm_col(c) for c in cab] != [_norm_col(c) for c in cab0]:
            raise ValueError(f"{fonte['name']} tem colunas diferentes de {fontes[0]['name']}; não dá para empilhar no mesmo cubo")
        todas += linhas
        origem.append({"analysis_id": aid, "file": fonte["name"], "sheet": aba, "rows": len(linhas),
                       "sha256": hashlib.sha256(raw).hexdigest(), "domain_id": fonte["domain_id"]})
    limpeza = []
    if body.get("regras"):
        import bi_teach
        todas, limpeza = bi_teach.aplicar_regras(cab0, todas, body["regras"])
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(cab0)
    w.writerows(todas)
    assunto = next((d.get("subject") or d.get("name") for d in reg.get("domains", []) if d["id"] == fontes[0]["domain_id"]), "")
    padrao = assunto + " — " + (Path(fontes[0]["name"]).stem if len(fontes) == 1 else f"{len(fontes)} fontes")
    nome = str(body.get("name") or "").strip() or padrao.strip(" —")
    arquivo = fontes[0]["name"] if len(fontes) == 1 else f"{len(fontes)} fontes empilhadas.csv"
    man = cube.propor_cubo(pid, nome, Path(arquivo).stem + ".csv", buf.getvalue().encode("utf-8"),
                           body.get("pack") or None, None, None)
    man["source"].update({"file": arquivo, "sheet": origem[0]["sheet"], "origin": origem})
    if limpeza:
        man["source"]["cleaning"] = limpeza
    if len(origem) == 1:
        man["source"]["sha256"] = origem[0]["sha256"]
    try:
        p, _d, fields, records, memoria = fs.inputs(pid, ids[0])
        itens = fs.assemble(fields, records, p._read(memoria, {}))
    except (ValueError, KeyError, OSError):
        itens = []
    n = aplicar_decisoes(man, itens)
    from core.cube.profile import agrupar
    agrupar(man["mapping"], man.get("profile"))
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
        elif len(parts) == 6 and parts[4] == "integrar" and method == "POST":
            # cubo integrado: junta dois cubos de assuntos diferentes pela chave (ex.: empenho + liquidação)
            from core.cube import integrar
            _projeto_existe(parts[2])
            body = _json_body(handler)
            if parts[5] == "sugerir":
                send(integrar.sugerir(parts[2], body.get("principal"), body.get("ligado"), body.get("ligados")))
            elif parts[5] == "diagnostico":
                send(integrar.diagnosticar(parts[2], body))
            elif parts[5] == "construir":
                send(integrar.construir_integrado(parts[2], body), 201)
            else:
                raise KeyError("Ação desconhecida")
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
            elif acao == "comparar":
                # planilha de conferência: lida, comparada e descartada; nada é gravado
                from bi_teach_api import _planilha
                from core.cube import comparar
                nome, dados = _planilha(handler)
                cab, linhas, _aba = _como_csv(nome, dados, None)
                send(comparar.comparar(pid, cid, nome, cab, linhas, json.loads(qs.get("op", ["{}"])[0])))
            elif acao == "build":
                body = _json_body(handler)
                send(cube.construir(pid, cid, body.get("mapping")))
            elif acao == "approve":
                body = _json_body(handler)
                if body.get("confirm") is not True:
                    raise ValueError("Aprovação exige confirmação explícita")
                send(cube.aprovar(pid, cid, str(body.get("by") or "")))
            elif acao == "ask":
                send(cube.perguntar(pid, cid, _json_body(handler)))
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
