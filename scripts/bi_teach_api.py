"""Rotas HTTP do fluxo "Ensinar o assunto" (ver bi_teach.py).

GET  /api/projects/<pid>/ensino                      sessões, glossário e memória do projeto
POST /api/projects/<pid>/ensino                      {"analysis_ids":[...], "nome"} cria a sessão
GET  /api/projects/<pid>/ensino/<sid>                sessão
POST /api/projects/<pid>/ensino/<sid>/traducao       {"nomes":{coluna:nome}, "glossario":{sigla:significado}}
POST /api/projects/<pid>/ensino/<sid>/limpeza        {"decisoes":{achado:acao}}
POST /api/projects/<pid>/ensino/<sid>/contexto       {"origem","grao","valores","objetivo","narrativa","documentos":[...]}
GET  /api/projects/<pid>/ensino/<sid>/prompt         prompt para executar no Claude (modo manual)
POST /api/projects/<pid>/ensino/<sid>/resposta       {"texto": resposta do Claude}
POST /api/projects/<pid>/ensino/<sid>/respostas      {"respostas":[{"pergunta","resposta"}], "complemento"} guarda o rascunho
POST /api/projects/<pid>/ensino/<sid>/complementar   idem + "campos":[ajustes]; abre nova rodada e devolve {"sessao","prompt"}
POST /api/projects/<pid>/ensino/<sid>/aprovar        {"confirm":true, "by", "campos":[ajustes]}
POST /api/projects/<pid>/ensino/<sid>/cubo           {"pack","name"} cria e constrói o cubo (reconstrói o mesmo se já existir)
POST /api/projects/<pid>/ensino/<sid>/corrigir       {"campos":[ajustes]} corrige o catálogo e reconstrói o mesmo cubo
As rotas /atualizacao-* (dados novos no mesmo assunto) estão descritas em bi_atualizar.py.
"""
from __future__ import annotations

import json
from urllib.parse import parse_qs, urlparse

import bi_teach as teach

MAX_BODY = 2_000_000


def _json(handler) -> dict:
    n = int(handler.headers.get("Content-Length") or 0)
    if n > MAX_BODY:
        raise ValueError("Corpo da requisição grande demais")
    d = json.loads(handler.rfile.read(n) or b"{}") if n else {}
    if not isinstance(d, dict):
        raise ValueError("Corpo inválido")
    return d


def _planilha(handler) -> tuple[str, bytes]:
    """Corpo binário. É sempre lido por inteiro, para o navegador receber a mensagem de erro."""
    from bi_factory_analytics_adapter import MAX_RAW_FILE_BYTES as limite
    n = int(handler.headers.get("Content-Length") or 0)
    if n > limite:
        while n > 0 and (b := handler.rfile.read(min(n, 1 << 20))):
            n -= len(b)
        raise ValueError(f"A planilha passa do limite de {limite // 1048576} MB. Mande só os períodos novos ou salve em CSV.")
    dados = handler.rfile.read(n)
    if not dados or len(dados) != n:
        raise ValueError("Arquivo vazio ou envio incompleto")
    return parse_qs(urlparse(handler.path).query).get("filename", [""])[0], dados


def dispatch(handler, method: str) -> bool:
    parts = urlparse(handler.path).path.strip("/").split("/")
    if len(parts) < 4 or parts[:2] != ["api", "projects"] or parts[3] != "ensino":
        return False
    send = handler._analytics_send
    pid = parts[2]
    try:
        if len(parts) == 4 and method == "GET":
            send({"sessoes": teach.listar(pid), "glossario": teach.glossario(pid), "memoria": teach.memoria(pid),
                  "perguntas": teach.PERGUNTAS})
        elif len(parts) == 4 and method == "POST":
            send(teach.criar(pid, _json(handler)), 201)
        elif len(parts) == 5 and method == "GET":
            send(teach.carregar(pid, parts[4]))
        elif len(parts) == 6 and method == "GET" and parts[5] == "prompt":
            send(teach.montar_prompt(pid, parts[4]))
        elif len(parts) == 6 and method == "POST" and parts[5].startswith("atualizacao-"):
            import bi_atualizar
            if parts[5] == "atualizacao-arquivo":
                nome, dados = _planilha(handler)
                try:
                    send(bi_atualizar.receber(pid, parts[4], nome, dados))
                except bi_atualizar.EstruturaDiferente as e:
                    send({"error": str(e), "estrutura": e.detalhe}, 422)
            elif parts[5] in bi_atualizar.ACOES:
                send(bi_atualizar.ACOES[parts[5]](pid, parts[4], _json(handler)))
            else:
                send({"error": "Rota de ensino inexistente"}, 404)
        elif len(parts) == 6 and method == "POST":
            fn = {"traducao": teach.salvar_traducao, "limpeza": teach.salvar_limpeza, "contexto": teach.salvar_contexto,
                  "resposta": teach.receber_resposta, "aprovar": teach.aprovar_catalogo, "cubo": teach.criar_cubo,
                  "corrigir": teach.corrigir_cubo, "respostas": teach.salvar_respostas,
                  "complementar": teach.complementar}.get(parts[5])
            if not fn:
                send({"error": "Rota de ensino inexistente"}, 404)
            else:
                send(fn(pid, parts[4], _json(handler)))
        else:
            send({"error": "Rota de ensino inexistente"}, 404)
    except KeyError as e:
        send({"error": str(e).strip("'\"")}, 404)
    except (ValueError, PermissionError) as e:
        send({"error": str(e)}, 400)
    return True
