"""Atualizar os dados de um assunto já ensinado, sem refazer tradução, contexto nem catálogo.

POST /api/projects/<pid>/ensino/<sid>/atualizacao-arquivo?filename=   corpo = planilha; confere a estrutura e devolve a prévia
POST /api/projects/<pid>/ensino/<sid>/atualizacao-previa              {"modo","nivel","data"} refaz a prévia com outra opção
POST /api/projects/<pid>/ensino/<sid>/atualizacao-confirmar           {"assinatura","modo","nivel","data","ciente"} grava e refaz o cubo
POST /api/projects/<pid>/ensino/<sid>/atualizacao-cancelar            descarta a planilha ainda não confirmada
POST /api/projects/<pid>/ensino/<sid>/atualizacao-retornar            {"carga","confirm":true} volta os dados a uma carga anterior

Regras:
- A planilha nova só entra se tiver as mesmas colunas (a ordem pode mudar) e se valores e datas forem legíveis.
  Recusada, nada é registrado.
- Modo "periodo" (padrão): os períodos que vieram na planilha substituem os mesmos períodos já guardados; os outros
  ficam. "tudo": a planilha nova passa a ser a única em uso. "acrescentar": soma as linhas, sem tirar nada.
- Nenhuma planilha é apagada. Cada carga guarda como foi composta; por isso dá para voltar a qualquer uma.
- O cubo é o MESMO (mesmo id e mesmos campos). A versão nova é montada à parte, conferida com os totais das
  planilhas e só então entra no lugar da anterior; se algo não bater, a anterior continua valendo.
- Os cubos integrados que usam este cubo são refeitos em seguida, com a mesma conferência.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import math
import re
import shutil
import threading
import uuid
from difflib import get_close_matches
from pathlib import Path

import bi_teach as teach

EM_USO = threading.Lock()
CORTE = {"dia": 10, "mes": 7, "ano": 4}
SEM_DATA = "(sem data)"
MODOS = ("periodo", "tudo", "acrescentar")


class EstruturaDiferente(ValueError):
    def __init__(self, msg, **detalhe):
        super().__init__(msg)
        self.detalhe = detalhe


# ---------------------------------------------------------------- cargas
def cargas(s: dict) -> list[dict]:
    """Histórico de cargas. Assunto criado antes desta função tem só a carga inicial."""
    if s.get("cargas"):
        return s["cargas"]
    return [{"id": "inicial", "tipo": "inicial", "em": s.get("criado_em"), "modo": "tudo", "camadas": ["inicial"],
             "arquivos": [{"analysis_id": o["analysis_id"], "file": o["file"], "rows": o["rows"]} for o in s["origem"]],
             "linhas": s.get("linhas")}]


def _csv(cab: list[str], linhas: list[list[str]]) -> bytes:
    b = io.StringIO()
    w = csv.writer(b, delimiter=";", lineterminator="\n")
    w.writerow(cab)
    w.writerows(linhas)
    return b.getvalue().encode("utf-8")


def _ler_csv(path: Path) -> tuple[list[str], list[list[str]]]:
    with open(path, encoding="utf-8", newline="") as f:
        r = csv.reader(f, delimiter=";")
        cab = next(r)
        return cab, list(r)


def _norm(c: str) -> str:
    import bi_cube_api as api
    return api._norm_col(c)


def _alinhar(cab0: list[str], cab: list[str], linhas: list[list[str]]) -> list[list[str]]:
    a, b = [_norm(c) for c in cab0], [_norm(c) for c in cab]
    if a == b:
        return linhas
    pos = [b.index(c) for c in a]
    return [[r[j] for j in pos] for r in linhas]


def _planilha(pid: str, s: dict, aid: str) -> list[list[str]]:
    """Linhas da planilha guardada, na ordem das colunas do assunto. A leitura fica em cache ao lado do original."""
    import bi_cube_api as api
    import bi_factory_analytics_adapter as analytics
    import bi_knowledge_domains as dom
    fonte = dom.source_for(dom.load(pid), aid)
    original = api._original(analytics, fonte, aid)
    cache = original.parent / ".tabela.csv"
    if cache.is_file():
        cab, linhas = _ler_csv(cache)
    else:
        aba = next((o.get("sheet") for o in s["origem"] if o["analysis_id"] == aid), None)
        cab, linhas, _ = api._como_csv(fonte["name"], original.read_bytes(), aba)
        tmp = cache.with_suffix(".tmp")
        tmp.write_bytes(_csv(cab, linhas))
        tmp.replace(cache)
    return _alinhar([c["coluna"] for c in s["colunas"]], cab, linhas)


def _entrar(blocos: list, carga: dict, linhas: list, cab: list[str]) -> list:
    """Aplica uma carga sobre o que já estava em uso. blocos: [(id da carga, linhas)]."""
    if carga["modo"] == "tudo":
        blocos = []
    elif carga["modo"] == "periodo":
        f, fora = _periodo_de(carga["data"], cab, carga["nivel"]), set(carga["periodos"])
        blocos = [(i, [r for r in ls if f(r) not in fora]) for i, ls in blocos]
    blocos = blocos + [(carga["id"], linhas)]
    # Cargas do começo sem nenhuma linha em uso não precisam mais ser relidas. As do meio ficam: elas também
    # dizem quais períodos das anteriores saíram.
    while len(blocos) > 1 and not blocos[0][1]:
        blocos = blocos[1:]
    return blocos


def compor(pid: str, s: dict, camadas: list[str]) -> list:
    cab = [c["coluna"] for c in s["colunas"]]
    por_id, blocos = {c["id"]: c for c in cargas(s)}, []
    for cid in camadas:
        c = por_id[cid]
        blocos = _entrar(blocos, c, [r for a in c["arquivos"] for r in _planilha(pid, s, a["analysis_id"])], cab)
    return blocos


def _juntas(blocos: list) -> list[list[str]]:
    return [r for _i, ls in blocos for r in ls]


def tabela_em_uso(pid: str, s: dict) -> tuple[list[str], list[list[str]], list[dict]] | None:
    """(colunas, linhas, planilhas) da carga atual; None quando só existe a carga inicial."""
    if not s.get("cargas"):
        return None
    blocos = compor(pid, s, cargas(s)[-1]["camadas"])
    return [c["coluna"] for c in s["colunas"]], _juntas(blocos), [o for o in s["origem"] if o.get("ativa", True)]


# ---------------------------------------------------------------- datas e períodos
def _periodo_de(data: dict, cab: list[str], nivel: str):
    from core.cube import tempo
    idx = {c: j for j, c in enumerate(cab)}
    if data.get("partes"):
        f = tempo.montar(data["partes"], idx)
    else:
        j = idx[data["coluna"]]
        f = lambda r: tempo.data_ou_periodo(r[j])  # noqa: E731
    n = CORTE[nivel]
    return lambda r: f(r)[:n]


def _datas(man: dict, cab: list[str], linhas: list[list[str]]) -> list[dict]:
    """Datas do cubo que podem dizer o período da carga: [{id, rotulo, partes|coluna, grao}]."""
    from core.cube import tempo
    idx = {c: j for j, c in enumerate(cab)}
    cols = [m["coluna"] for m in man["mapping"] if m["papel"] == "tempo" and m["coluna"] in idx]
    rotulos = {m["coluna"]: m["label"] for m in man["mapping"]}
    out, usadas = [], set()
    for g in tempo.partes(cols, linhas, idx):
        usadas |= set(g["columns"]) | ({g["data"]} if g["data"] else set())
        if g["data"]:
            out.append({"coluna": g["data"], "rotulo": rotulos[g["data"]]})
        else:
            out.append({"partes": g["parts"], "rotulo": tempo.rotulo(g["parts"], rotulos)})
    out += [{"coluna": c, "rotulo": rotulos[c]} for c in cols if c not in usadas]
    validas = []
    for d in out:
        f = _periodo_de(d, cab, "dia")
        ps = [p for p in map(f, linhas[::max(1, len(linhas) // 5000)]) if p]
        if ps:
            n = max(len(p) for p in ps)
            validas.append(d | {"id": d.get("coluna") or " + ".join(d["partes"].values()),
                                "grao": "dia" if n == 10 else "mes" if n == 7 else "ano"})
    return validas


def _nome_periodo(p: str) -> str:
    from core.cube import tempo
    if not p:
        return SEM_DATA
    if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", p):
        return (p[8:] + "/" if len(p) == 10 else "") + tempo.MESES[int(p[5:7]) - 1] + "/" + p[:4]
    return p


# ---------------------------------------------------------------- estrutura
def conferir_estrutura(s: dict, man: dict, cab: list[str], linhas: list[list[str]]) -> tuple[list[list[str]], bool]:
    """Mesmas colunas? Devolve as linhas na ordem do assunto e se a ordem era outra. Não analisa o conteúdo todo."""
    from core.cube.profile import numero
    cab0 = [c["coluna"] for c in s["colunas"]]
    a, b = {_norm(c): c for c in cab0}, {_norm(c): c for c in cab}
    faltam, sobram = [a[k] for k in a if k not in b], [b[k] for k in b if k not in a]
    if faltam or sobram or len(a) != len(cab0) or len(b) != len(cab):
        if not faltam and not sobram and [_norm(c) for c in cab] == [_norm(c) for c in cab0]:
            return _alinhar(cab0, cab, linhas), False
        parecidas = {}
        for f in faltam:
            m = get_close_matches(_norm(f), [_norm(x) for x in sobram], 1, 0.6)
            if m:
                parecidas[f] = b[m[0]]
        raise EstruturaDiferente("A planilha não tem a mesma estrutura deste assunto. Nada foi alterado.",
                                 faltam=faltam, sobram=sobram, parecidas=parecidas, esperadas=cab0)
    if not linhas:
        raise EstruturaDiferente("A planilha tem as colunas certas, mas nenhuma linha. Nada foi alterado.")
    novas = _alinhar(cab0, cab, linhas)
    ilegiveis = []
    for m in man["mapping"]:
        if m["papel"] == "medida" and m["coluna"] in cab0:
            j = cab0.index(m["coluna"])
            vals = [r[j] for r in novas if r[j].strip()]
            ruins = [v for v in vals if numero(v) is None]
            antes = next(c["numerico_pct"] for c in s["colunas"] if c["coluna"] == m["coluna"])
            if vals and 100 * (1 - len(ruins) / len(vals)) < min(95, antes - 1):
                ilegiveis.append(f"{m['coluna']}: {len(ruins):,} de {len(vals):,} valores não são números (ex.: {teach._mascarar(ruins[0])[:40]})".replace(",", "."))
    if ilegiveis:
        raise EstruturaDiferente("As colunas são as mesmas, mas o conteúdo de campos de valor mudou de formato. Nada foi alterado.", ilegiveis=ilegiveis)
    return novas, [_norm(c) for c in cab] != [_norm(c) for c in cab0]


# ---------------------------------------------------------------- pendente (enviada e ainda não confirmada)
def _pendente(pid: str, sid: str) -> Path:
    return teach._pasta(pid) / "pendentes" / teach._sid(sid)


def cancelar(pid: str, sid: str, _body: dict | None = None) -> dict:
    shutil.rmtree(_pendente(pid, sid), ignore_errors=True)
    return {"cancelada": True}


def _pronto(pid: str, sid: str) -> tuple[dict, dict]:
    from core.cube import builder
    s = teach.carregar(pid, sid)
    c = s.get("cubo") or {}
    if not c.get("id"):
        raise ValueError("Termine o assunto e gere o cubo antes de atualizar os dados")
    man = builder.carregar(pid, c["id"])
    if not man.get("storage"):
        raise ValueError("Gere o cubo antes de atualizar os dados")
    if c.get("regras", s.get("regras") or {}) != (s.get("regras") or {}):
        raise ValueError("Há decisões de limpeza que ainda não foram para o cubo. Gere o cubo de novo antes de atualizar os dados.")
    return s, man


def receber(pid: str, sid: str, nome: str, dados: bytes) -> dict:
    import bi_cube_api as api
    from bi_factory_analytics_adapter import SUPPORTED_EXTENSIONS
    s, man = _pronto(pid, sid)
    nome = str(nome or "").strip()
    if not nome or len(nome) > 160 or "/" in nome or "\\" in nome or Path(nome).suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise ValueError("Envie uma planilha XLSX, XLSM ou CSV")
    sha = hashlib.sha256(dados).hexdigest()
    if any(o.get("sha256") == sha and o.get("ativa", True) for o in s["origem"]):
        raise ValueError("Esta é a mesma planilha que já está em uso neste assunto. Nada foi alterado.")
    aba0 = s["origem"][-1].get("sheet")
    try:
        cab, linhas, aba = api._como_csv(nome, dados, aba0)
    except ValueError as e:
        if "Aba inexistente" not in str(e):
            raise
        cab, linhas, aba = api._como_csv(nome, dados, None)
    novas, reordenada = conferir_estrutura(s, man, cab, linhas)
    p = _pendente(pid, sid)
    shutil.rmtree(p, ignore_errors=True)
    p.mkdir(parents=True)
    (p / "original").write_bytes(dados)
    (p / "tabela.csv").write_bytes(_csv([c["coluna"] for c in s["colunas"]], novas))
    teach._gravar(p / "meta.json", {"id": uuid.uuid4().hex, "arquivo": nome, "sha256": sha, "aba": aba, "linhas": len(novas), "reordenada": reordenada})
    try:
        return previa(pid, sid, {})
    except Exception:
        cancelar(pid, sid)
        raise


# ---------------------------------------------------------------- prévia
def _resumir(linhas, cab, medidas, f) -> tuple[dict, dict]:
    """{período: [linhas, soma de cada medida]} e o total geral, já com a limpeza aplicada."""
    from core.cube.profile import numero
    js = [cab.index(m["coluna"]) for m in medidas]
    grupos: dict[str, list] = {}
    for r in linhas:
        grupos.setdefault(f(r) if f else "", []).append([numero(r[j]) or 0.0 for j in js])
    por = {k: [len(v)] + [math.fsum(x[i] for x in v) for i in range(len(js))] for k, v in grupos.items()}
    total = [sum(v[0] for v in por.values())] + [math.fsum(v[i + 1] for v in por.values()) for i in range(len(js))]
    return por, total


def _faixa(ps) -> dict:
    """mês -> (primeiro dia, último dia)."""
    out = {}
    for p in ps:
        a = out.get(p[:7])
        out[p[:7]] = (min(p, a[0]), max(p, a[1])) if a else (p, p)
    return out


def _planejar(pid: str, sid: str, op: dict) -> dict:
    s, man = _pronto(pid, sid)
    p = _pendente(pid, sid)
    meta = teach._ler(p / "meta.json", None)
    if meta is None:
        raise ValueError("Envie a planilha nova")
    cab, novas = _ler_csv(p / "tabela.csv")
    atuais = compor(pid, s, cargas(s)[-1]["camadas"])
    velhas = _juntas(atuais)
    datas = _datas(man, cab, velhas)
    modo = op.get("modo") or ("periodo" if datas else "tudo")
    if modo not in MODOS or (modo == "periodo" and not datas):
        raise ValueError("Escolha como a planilha nova entra")
    data = next((d for d in datas if d["id"] == op.get("data")), datas[0] if datas else None)
    avisos, conferir, carga, nivel, niveis = [], [], {"modo": modo}, None, []
    if data:
        fino = _periodo_de(data, cab, "dia")
        pv, pn = [fino(r) for r in velhas], [fino(r) for r in novas]
        lidas, lidas_v = sum(1 for x in pn if x) / len(pn), sum(1 for x in pv if x) / max(len(pv), 1)
        if lidas < lidas_v / 2:
            raise EstruturaDiferente(f"As colunas são as mesmas, mas a data ({data['rotulo']}) não foi reconhecida na maior parte das linhas. Nada foi alterado.")
        niveis = ["dia", "mes", "ano"][["dia", "mes", "ano"].index(data["grao"]):]
        nivel = op.get("nivel") if op.get("nivel") in niveis else None
        if nivel is None:
            nivel = data["grao"]
            if nivel == "dia":  # se a planilha traz os meses inteiros, troca o mês todo: lançamento excluído na origem também sai
                fv, fn = _faixa(x for x in pv if x), _faixa(x for x in pn if x)
                if all(m not in fv or (a <= fv[m][0] and b >= fv[m][1]) for m, (a, b) in fn.items()):
                    nivel = "mes"
    if modo == "periodo":
        n = CORTE[nivel]
        cv, cn = {}, {}
        for lista, cont in ((pv, cv), (pn, cn)):
            for x in lista:
                cont[x[:n]] = cont.get(x[:n], 0) + 1
        periodos = set(cn)
        if "" in cn and cn[""] < cv.get("", 0):
            periodos.discard("")
            conferir.append(f"A planilha nova tem {cn['']:,} linhas sem data, e já havia {cv['']:,}. Sem data não dá para saber o que substitui o quê: "
                            "as antigas ficam e as novas entram junto. Pode haver repetição.".replace(",", "."))
        carga |= {"nivel": nivel, "data": {k: data[k] for k in ("partes", "coluna", "rotulo") if k in data}, "periodos": sorted(periodos)}
        com = sorted(x for x in cn if x)
        if com:
            ausentes = sorted(x for x in cv if x and com[0] < x < com[-1] and x not in cn)
            if ausentes:
                avisos.append(f"{len(ausentes)} período(s) entre {_nome_periodo(com[0])} e {_nome_periodo(com[-1])} não vieram na planilha nova e continuam como estavam: "
                              + ", ".join(map(_nome_periodo, ausentes[:6])) + ("…" if len(ausentes) > 6 else "") + ".")
    if modo == "acrescentar":
        tem = {tuple(r) for r in velhas}
        rep = sum(1 for r in novas if tuple(r) in tem)
        if rep:
            conferir.append(f"{rep:,} linhas da planilha nova já existem iguais nos dados atuais e serão somadas de novo.".replace(",", "."))
    if meta["reordenada"]:
        avisos.append("As colunas vieram em outra ordem; o sistema já as colocou na ordem do assunto.")
    carga["id"] = "car-" + meta["id"][:12]
    blocos = _entrar(atuais, carga, novas, cab)
    depois = _juntas(blocos)
    regras = s.get("regras") or {}
    medidas = [m for m in man["mapping"] if m["papel"] == "medida"]
    f = (lambda g: lambda r: g(r))(_periodo_de(data, cab, "mes")) if data else None
    v_limpa, n_limpa = teach.aplicar_regras(cab, velhas, regras)[0], teach.aplicar_regras(cab, depois, regras)
    por_v, tot_v = _resumir(v_limpa, cab, medidas, f)
    por_n, tot_n = _resumir(n_limpa[0], cab, medidas, f)
    zero = [0] * (len(medidas) + 1)
    difere = lambda a, b: a[0] != b[0] or any(abs(x - y) >= 0.005 for x, y in zip(a[1:], b[1:]))  # noqa: E731
    linhas = [{"periodo": _nome_periodo(k) if data else "Todos os dados", "antes": por_v.get(k, zero), "depois": por_n.get(k, zero), "chave": k}
              for k in sorted({*por_v, *por_n}, reverse=True)]
    mudam = [x for x in linhas if difere(x["antes"], x["depois"])]
    menos = [x for x in mudam if x["depois"][0] < x["antes"][0]]
    if menos:
        conferir.append(f"Ficam com menos linhas do que hoje: " + ", ".join(f"{x['periodo']} (de {x['antes'][0]:,} para {x['depois'][0]:,})".replace(",", ".") for x in menos[:6])
                        + ("…" if len(menos) > 6 else "") + ". Confira se a planilha nova traz esses períodos inteiros.")
    ultimo = max((k for k in por_v if k), default="")
    antigos = [x for x in mudam if x["chave"] and x["chave"] < ultimo and x not in menos and x["antes"][0]]
    if antigos:
        avisos.append(f"{len(antigos)} mês(es) já fechado(s) mudaram de valor ou de quantidade: " + ", ".join(x["periodo"] for x in antigos[:6]) + ("…" if len(antigos) > 6 else "") + ".")
    if not mudam:
        avisos.append("Nenhum total muda com esta planilha.")
    opcoes = {"modo": modo, "nivel": nivel, "data": data["id"] if data else None}
    base = json.dumps([meta["id"], cargas(s)[-1]["id"], s.get("regras"), man["mapping"], opcoes, tot_n], sort_keys=True, ensure_ascii=False)
    com = sorted(x for x in (pn if data else []) if x)
    return {"s": s, "man": man, "meta": meta, "cab": cab, "carga": carga, "blocos": blocos, "brutas": depois, "limpas": n_limpa, "esperado": tot_n,
            "publico": {"arquivo": meta["arquivo"], "linhas_arquivo": meta["linhas"], "colunas": len(cab), "opcoes": opcoes,
                        "modos": [m for m in MODOS if m != "periodo" or datas], "niveis": niveis if modo == "periodo" else [],
                        "datas": [{"id": d["id"], "rotulo": d["rotulo"]} for d in datas],
                        "de": _nome_periodo(com[0]) if com else None, "ate": _nome_periodo(com[-1]) if com else None,
                        "medidas": [m["label"] for m in medidas], "antes": tot_v, "depois": tot_n,
                        "periodos": [{k: x[k] for k in ("periodo", "antes", "depois")} for x in mudam[:36]], "mudam": len(mudam), "iguais": len(linhas) - len(mudam),
                        "avisos": avisos, "conferir": conferir, "assinatura": hashlib.sha256(base.encode()).hexdigest()[:16]}}


def previa(pid: str, sid: str, body: dict) -> dict:
    return _planejar(pid, sid, body)["publico"]


# ---------------------------------------------------------------- publicar
def _publicar(pid: str, s: dict, man: dict, carga: dict, brutas: list, limpas: tuple, esperado: list, origem: list) -> tuple[dict, dict]:
    """Refaz o mesmo cubo com as linhas novas, conferindo antes de trocar, e grava a carga no assunto."""
    from core.cube import builder
    cab = [c["coluna"] for c in s["colunas"]]
    linhas, limpeza = limpas
    if not linhas:
        raise ValueError("Depois da limpeza não sobrou nenhuma linha. Nada foi alterado.")
    ativas = [o for o in origem if o["ativa"]]
    medidas = [m for m in man["mapping"] if m["papel"] == "medida"]

    def conferir(con):
        r = con.execute("SELECT COUNT(*)" + "".join(f', COALESCE(SUM("{m["key"]}"),0)' for m in medidas) + " FROM fato").fetchone()
        if r[0] != esperado[0] or any(abs(a - b) >= 0.01 for a, b in zip(r[1:], esperado[1:])):
            raise ValueError("Os totais do cubo novo não batem com os das planilhas. Nada foi alterado.")
    novo = builder.trocar_dados(pid, man["id"], _csv(cab, linhas), conferir, {
        "file": ativas[0]["file"] if len(ativas) == 1 else f"{len(ativas)} planilhas", "rows": len(linhas), "origin": ativas,
        "sha256": hashlib.sha256("".join(o["sha256"] for o in ativas).encode()).hexdigest() if len(ativas) != 1 else ativas[0]["sha256"],
        "cleaning": limpeza})
    s = teach.carregar(pid, s["id"])
    historico = cargas(s)
    s["origem"], s["linhas"], s["cargas"] = origem, len(brutas), historico + [carga | {"em": teach._agora(), "linhas": len(linhas), "totais": dict(zip((m["label"] for m in medidas), esperado[1:]))}]
    novos_achados = teach.reanalisar(pid, s, cab, brutas)
    s["cubo"]["atualizado_em"] = teach._agora()
    teach._salvar(pid, s)
    from core.cube import integrar
    return novo, {"novos_achados": novos_achados, "integrados": integrar.refazer_dependentes(pid, man["id"])}


def _origem_ativa(s: dict, camadas: list[str], extras: list[dict], por_id: dict) -> list[dict]:
    ativos = {a["analysis_id"] for c in camadas for a in por_id[c]["arquivos"]}
    return [o | {"ativa": o["analysis_id"] in ativos} for o in s["origem"] + extras]


def _com_trava(fn):
    def f(pid, sid, body):
        if not EM_USO.acquire(blocking=False):
            raise ValueError("Já há uma atualização em andamento. Espere terminar e tente de novo.")
        try:
            return fn(pid, sid, body)
        finally:
            EM_USO.release()
    return f


@_com_trava
def confirmar(pid: str, sid: str, body: dict) -> dict:
    import bi_data_intake as intake
    import bi_factory_analytics_adapter as analytics
    import bi_factory_projects as projects
    import bi_knowledge_domains as dom
    plano = _planejar(pid, sid, body)
    pub, s, meta = plano["publico"], plano["s"], plano["meta"]
    if body.get("assinatura") != pub["assinatura"]:
        raise ValueError("Algo mudou desde a conferência. Confira a prévia de novo antes de atualizar.")
    if pub["conferir"] and body.get("ciente") is not True:
        raise ValueError("Confira os pontos de atenção e marque que está ciente")
    p = _pendente(pid, sid)
    dominio = dom.source_for(dom.load(pid), s["origem"][0]["analysis_id"])["domain_id"]
    aid = intake.intake(pid, {"project_id": pid, "mode": "existing", "domain_id": dominio, "filename": meta["arquivo"], "data": (p / "original").read_bytes()})["analysis_id"]
    try:
        shutil.copyfile(p / "tabela.csv", analytics.RAW_DIRECTORY / aid / ".tabela.csv")
        arq = {"analysis_id": aid, "file": meta["arquivo"], "sheet": meta["aba"], "rows": meta["linhas"], "sha256": meta["sha256"], "domain_id": dominio}
        carga = plano["carga"] | {"tipo": "atualizacao", "arquivos": [{k: arq[k] for k in ("analysis_id", "file", "rows")}],
                                  "camadas": [i for i, _ls in plano["blocos"]], "ciente": pub["conferir"]}
        por_id = {c["id"]: c for c in cargas(s)} | {carga["id"]: carga}
        man, extra = _publicar(pid, s, plano["man"], carga, plano["brutas"], plano["limpas"], plano["esperado"], _origem_ativa(s, carga["camadas"], [arq], por_id))
    except Exception:  # nada pela metade: a planilha nova também não fica registrada
        if aid not in {o["analysis_id"] for o in teach.carregar(pid, sid)["origem"]}:
            import bi_exclusao
            with projects.LOCK:
                reg = dom.load(pid)
                reg["sources"] = [x for x in reg["sources"] if x["analysis_id"] != aid]
                projects._write(dom.context(pid)[2], reg)
            shutil.rmtree(analytics.RAW_DIRECTORY / aid, ignore_errors=True)
            bi_exclusao._apagar_analise(aid)
        raise
    cancelar(pid, sid)
    return {"sessao": teach.carregar(pid, sid), "cubo": man, **extra}


@_com_trava
def retornar(pid: str, sid: str, body: dict) -> dict:
    """Volta os dados a uma carga anterior. As planilhas posteriores continuam guardadas."""
    if body.get("confirm") is not True:
        raise ValueError("Confirme que quer voltar os dados")
    s, man = _pronto(pid, sid)
    hist = cargas(s)
    alvo = next((c for c in hist if c["id"] == body.get("carga")), None)
    if alvo is None:
        raise KeyError("Carga não encontrada")
    if alvo is hist[-1] or alvo["camadas"] == hist[-1]["camadas"]:
        raise ValueError("Estes já são os dados em uso")
    cab = [c["coluna"] for c in s["colunas"]]
    brutas = _juntas(compor(pid, s, alvo["camadas"]))
    limpas = teach.aplicar_regras(cab, brutas, s.get("regras") or {})
    _por, esperado = _resumir(limpas[0], cab, [m for m in man["mapping"] if m["papel"] == "medida"], None)
    carga = {"id": "car-" + uuid.uuid4().hex[:12], "tipo": "retorno", "modo": "retorno", "arquivos": [], "camadas": alvo["camadas"], "para": alvo["id"]}
    por_id = {c["id"]: c for c in hist}
    novo, extra = _publicar(pid, s, man, carga, brutas, limpas, esperado, _origem_ativa(s, alvo["camadas"], [], por_id))
    return {"sessao": teach.carregar(pid, sid), "cubo": novo, **extra}


ACOES = {"atualizacao-previa": previa, "atualizacao-confirmar": confirmar, "atualizacao-cancelar": cancelar, "atualizacao-retornar": retornar}
