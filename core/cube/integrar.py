"""Cubo integrado genérico: junta N cubos (datamarts) de qualquer assunto numa fato só.

Exemplos:
- Finanças: Empenho (principal) + Liquidação + Pagamento, pela chave do empenho (número + UG).
- RH: Cadastro/Rubricas (principal) + Vantagens + Descontos, pela matrícula e pelo mês (competência).

Configuração (spec):
    {"principal": <cubo>, "chave": [dimensões do principal], "tipo_a": "Servidor",
     "tempo": {"dim": <data do principal>, "nivel": "dia"|"mes"|"ano"} | None,
     "ligados": [{"cubo": <cubo>, "chave": {dim_principal: dim_do_ligado}, "tempo": <data do ligado>,
                  "tipo": "Vantagem", "comparar": bool}],
     "grao": "fato_principal" | "fato" | "chave" | "lancamento", "name": "..."}
("fato_principal" = uma linha por lançamento do principal, que traz o resto dos outros cubos, e é o padrão da
tela; "fato" = fato geral com os lançamentos de todos. As duas têm chave própria por cubo: ver fato_geral.py.)
(O formato antigo de dois cubos, com "ligado" e "chave": [{"a","b"}], continua aceito.)

Regras (para os totais nunca se perderem nem dobrarem):
- O item do cubo integrado é a CHAVE do principal (+ o período, se houver junção pelo tempo).
- grao "chave": uma linha por item, com a soma de cada cubo daquela mesma chave (e período).
  grao "lancamento": uma linha por lançamento de origem, com "Tipo de lançamento"; o ligado herda as
  dimensões do principal pela chave.
- Linha de um ligado sem correspondente no principal NÃO entra; é contada e somada na conciliação.
  Item do principal sem ligado é permitido (ex.: empenho não liquidado, servidor sem desconto).
- Sem junção pelo tempo e com número que recomeça a cada ano (chave sem o ano), a linha ligada vai
  para o item do ano mais recente que não seja posterior à data dela; se todos forem posteriores (ex.: o
  empenho é de antes do primeiro pagamento), para o mais próximo ("por aproximação").
- Dimensões com o mesmo nome no principal e no ligado ficam do principal (dimensões em comum).
- Conciliação gravada no manifesto: total de origem = no cubo integrado + fora da ligação, por cubo.
"""
from __future__ import annotations

import csv
import io
import os
import re
import shutil
import sqlite3
import unicodedata
from functools import lru_cache

from . import builder, casar
from .profile import chave as _chave
from .tempo import RE_NIVEL, SUFIXOS

SEM = "(não se aplica)"
VARIOS = "(vários)"
MAX_LIGADOS = 9
BRANCO = (None, "", "(não informado)", "(sem data)")  # como o cubo grava campo vazio
FATOS = ("fato_principal", "fato")
NIVEIS = {"dia": 10, "mes": 7, "ano": 4}
NOME_NIVEL = {"dia": "dia", "mes": "mês", "ano": "ano"}
PARTICIPIO = {"empenho": "empenhado", "liquidação": "liquidado", "liquidacao": "liquidado", "pagamento": "pago",
              "empenhos": "empenhado", "liquidações": "liquidado", "pagamentos": "pago"}


# ---------------------------------------------------------------- utilitários
def _con(man: dict) -> sqlite3.Connection:
    if not man.get("storage"):
        raise ValueError(f"O cubo “{man.get('name')}” ainda não foi construído")
    return sqlite3.connect(f"file:{builder.pasta(man['project_id'], man['id']) / man['storage']['file']}?mode=ro", uri=True)


def _norm(v) -> str:
    return _norm_txt(str(v)) if v is not None else ""


@lru_cache(maxsize=1 << 17)
def _norm_txt(v: str) -> str:
    """Normaliza a chave: sem espaços, sem acentos, sem caixa, sem zeros à esquerda em números.
    Em nomes (sem dígitos) a pontuação também não conta: "Saúde - SESAU" = "SAUDE – SESAU"."""
    s = re.sub(r"\s+", "", v).lower()
    if not s.isascii():
        s = "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c))
    if s and not re.search(r"\d", s):
        return re.sub(r"[\W_]+", "", s)
    return s.lstrip("0") or ("0" if s else "") if s.isdigit() else s


def builder_label(d: dict) -> str:
    return re.sub(r"\s+", " ", str(d.get("label") or "")).strip().lower()


def _base(d: dict) -> str:
    """"Unidade gestora (código)" e "Unidade gestora" são a mesma dimensão."""
    return re.sub(r"\s*\(c[oó]digo\)\s*$", "", builder_label(d))


def _datas(man: dict) -> list[dict]:
    """Dimensões de data completa (não Ano/Mês)."""
    return [d for d in man["dimensions"] if d.get("kind") == "tempo" and not RE_NIVEL.search(d["key"])]


def _data_principal(man: dict) -> str | None:
    d = _datas(man)
    return d[0]["key"] if d else None


def _mapa_por_key(man: dict) -> dict:
    return {m["key"]: m for m in man.get("mapping") or []}


def _atributos(man: dict, excluir: set[str]) -> list[dict]:
    """Dimensões levadas ao cubo integrado (sem Ano/Mês, que são refeitos a partir da data)."""
    out = []
    for d in man["dimensions"]:
        if d["key"] in excluir or (RE_NIVEL.search(d["key"]) and d.get("kind") == "tempo"):
            continue
        if d.get("kind") in ("dimensao", "degenerada", "derivada", "chave", "tempo"):
            out.append(d)
    return out


def _medidas_soma(man: dict) -> list[dict]:
    return [m for m in man["measures"] if m.get("agg") == "sum"]


def _ler(man: dict, cols: list[str]) -> list[tuple]:
    con = _con(man)
    try:
        return con.execute("SELECT " + ", ".join(f'"{c}"' for c in cols) + " FROM fato").fetchall()
    finally:
        con.close()


def _soma(linhas, idx, medidas):
    return {m["key"]: round(sum(float(r[idx[m["column"]]] or 0) for r in linhas), 2) for m in medidas}


def _participio(w: str) -> str | None:
    return PARTICIPIO.get(w.strip().lower())


def _plural(w: str) -> str:
    w = w.strip().lower()
    if w.endswith("ção"):
        return w[:-3] + "ções"
    if w.endswith("ão"):
        return w[:-2] + "ões"
    if w.endswith("m"):
        return w[:-1] + "ns"  # vantagem → vantagens
    if w.endswith("l") and not w.endswith("il"):
        return w[:-1] + "is"  # pessoal → pessoais
    if w.endswith("r") or w.endswith("z"):
        return w + "es"
    return w if w.endswith("s") else w + "s"


def _periodo(data, nivel: str) -> str:
    d = str(data or "")
    return d[:NIVEIS[nivel]] if re.match(r"\d{4}", d) else ""


def _inicio_periodo(per: str, nivel: str) -> str:
    if not per:
        return ""
    return per + ("-01" if nivel == "mes" else "-01-01" if nivel == "ano" else "")


def _resumo(m: dict) -> dict:
    return {"id": m["id"], "name": m["name"], "rows": (m.get("storage") or {}).get("rows"),
            "dimensions": [{"key": d["key"], "label": d["label"], "kind": d.get("kind"), "cardinality": d.get("cardinality")}
                           for d in m["dimensions"]],
            "datas": [{"key": d["key"], "label": d["label"]} for d in _datas(m)],
            "measures": [{"key": x["key"], "label": x["label"]} for x in _medidas_soma(m)]}


def _candidatos(man: dict) -> dict:
    mapa, out = _mapa_por_key(man), {}
    for d in man["dimensions"]:
        if d.get("kind") not in ("dimensao", "degenerada") or (mapa.get(d["key"]) or {}).get("parte") == "descricao":
            continue  # a chave é o código; a descrição do mesmo grupo não entra
        out.setdefault(_base(d), d)
    for d in man["dimensions"]:  # só tem o nome, sem código (ex.: unidade gestora do pagamento)
        if d.get("kind") in ("dimensao", "degenerada"):
            out.setdefault(_base(d), d)
    return out


def _valores(man: dict, d: dict) -> set[str]:
    con = _con(man)
    try:
        return {_norm(r[0]) for r in con.execute(f'SELECT DISTINCT "{d["key"]}" FROM fato LIMIT 20000')} - {"", _norm(BRANCO[2])}
    finally:
        con.close()


def _distintos(man: dict, key: str) -> list[str]:
    con = _con(man)
    try:
        return [str(r[0]) for r in con.execute(f'SELECT DISTINCT "{key}" FROM fato WHERE COALESCE("{key}", \'\') NOT IN (\'\', \'(não informado)\') LIMIT {casar.MAX_NOMES + 1}')]
    finally:
        con.close()


def _semelhanca(a: dict, da: dict, b: dict, db: dict) -> float:
    """Quanto dos valores é reconhecido nos dois campos; nomes escritos de outra forma também contam."""
    pct = _coincide(_valores(a, da), _valores(b, db))
    if pct < 0.9:
        va, vb = _distintos(a, da["key"]), _distintos(b, db["key"])
        if casar.sao_nomes(va) and casar.sao_nomes(vb):
            pct = max(pct, len(casar.casar(va, vb)["pares"]) / len(va))
    return pct


def _coincide(a: set, b: set) -> float:
    return len(a & b) / max(1, min(len(a), len(b)))


def _par(man: dict, padrao: dict, base: str, valores: set | None) -> str:
    if valores is None:
        return padrao["key"]
    op = [d for d in man["dimensions"] if d.get("kind") in ("dimensao", "degenerada") and _base(d) == base]
    return max(op, key=lambda d: (_coincide(valores, _valores(man, d)), d is padrao))["key"]


# ---------------------------------------------------------------- sugestão
def sugerir(pid: str, principal: str, ligado: str | None = None, ligados: list | None = None) -> dict:
    """Para o principal e cada ligado: as dimensões com o mesmo nome (candidatas à chave) e as datas.
    A chave sugerida é o que o principal tem em comum com TODOS os ligados."""
    a = builder.carregar(pid, principal)
    ids = [x for x in (ligados or ([ligado] if ligado else [])) if x]
    bs = [builder.carregar(pid, x) for x in ids]
    ca = _candidatos(a)
    ca_vals = {}
    for k in ca:  # mesma dimensão com código e nome: vale o campo cujos valores existem nos outros cubos
        lados = [[d for d in m["dimensions"] if d.get("kind") in ("dimensao", "degenerada") and _base(d) == k] for m in [a, *bs]]
        if max(map(len, lados)) < 2:
            continue
        nota = {d["key"]: sum(max((_semelhanca(a, d, b, x) for x in l), default=0) for b, l in zip(bs, lados[1:])) for d in lados[0]}
        melhor = max(lados[0], key=lambda d: (nota[d["key"]], d is ca[k]))
        ca[k], ca_vals[k] = melhor, _valores(a, melhor)
    por_ligado, comuns = [], None
    for b in bs:
        cb = _candidatos(b)
        mapa = {ca[k]["key"]: _par(b, cb[k], k, ca_vals.get(k)) for k in ca if k in cb}
        coincide = {}
        for k in ca:
            if k in cb:
                # entre os campos de mesmo nome do outro cubo (código, nome), o que mais se parece com o do principal
                lado = [d for d in b["dimensions"] if d.get("kind") in ("dimensao", "degenerada") and _base(d) == k]
                pct, key = max(((_semelhanca(a, ca[k], b, d), d["key"]) for d in lado), key=lambda x: (x[0], x[1] == mapa[ca[k]["key"]]))
                mapa[ca[k]["key"]] = key
                coincide[ca[k]["key"]] = round(100 * pct)
        por_ligado.append({"cubo": _resumo(b), "mapa": mapa, "coincide": coincide, "datas": [{"key": d["key"], "label": d["label"]} for d in _datas(b)]})
        comuns = set(mapa) if comuns is None else comuns & set(mapa)
    ordem = [d["key"] for d in a["dimensions"]]
    rotulo = {d["key"]: d["label"] for d in a["dimensions"]}
    prioridade = lambda k: (0 if re.search(r"empenho|matr[ií]cula|n[uú]mero", rotulo[k], re.I) else 1, ordem.index(k))  # noqa: E731
    chave = sorted(comuns or [], key=prioridade)
    # fato geral: cada cubo tem a sua chave; entram os campos em comum cujos valores existem mesmo nos dois
    fato = sorted({k for x in por_ligado for k, pct in x["coincide"].items() if pct >= 50}, key=prioridade)
    out = {"principal": _resumo(a), "chave_principal": chave, "chave_fato": fato, "ligados": por_ligado}
    if len(bs) == 1:  # formato antigo (dois cubos)
        out["ligado"] = por_ligado[0]["cubo"]
        out["chave"] = [{"a": k, "b": por_ligado[0]["mapa"][k], "label": rotulo[k]} for k in chave]
    return out


# ---------------------------------------------------------------- leitura e ligação
def _normalizar(spec: dict) -> dict:
    spec = dict(spec or {})
    if not spec.get("ligados") and spec.get("ligado"):
        pares = [p for p in spec.get("chave") or [] if isinstance(p, dict) and p.get("a") and p.get("b")]
        spec["chave"] = [p["a"] for p in pares]
        spec["ligados"] = [{"cubo": spec["ligado"], "chave": {p["a"]: p["b"] for p in pares},
                            "tipo": spec.get("tipo_b"), "comparar": spec.get("comparar", True)}]
    return spec


def _principal(pid: str, spec: dict) -> dict:
    a = builder.carregar(pid, spec.get("principal"))
    da = {d["key"]: d for d in a["dimensions"]}
    ka = [k for k in (spec.get("chave") or []) if k]
    if not ka:
        raise ValueError("Escolha a chave que liga os cubos (ex.: matrícula, número do empenho)")
    if any(k not in da for k in ka):
        raise ValueError("Chave inexistente no cubo principal")
    tempo = spec.get("tempo") or None
    if tempo:
        if tempo.get("nivel") not in NIVEIS:
            raise ValueError("Nível de tempo deve ser dia, mês ou ano")
        if tempo.get("dim") not in {d["key"] for d in _datas(a)}:
            raise ValueError("Escolha a data do cubo principal para juntar pelo tempo")
    dta = (tempo or {}).get("dim") or _data_principal(a)
    ma = [m for m in _medidas_soma(a) if not spec.get("medidas_a") or m["key"] in spec["medidas_a"]]
    attrs = _atributos(a, set())
    cols = list(dict.fromkeys(ka + [d["key"] for d in attrs] + ([dta] if dta else []) + [m["column"] for m in ma]))
    linhas = _ler(a, cols)
    ia = {c: i for i, c in enumerate(cols)}
    ano_auto = not tempo and not any(re.search(r"_ano$", k) for k in ka)
    ident, ids = {}, []  # chave normalizada -> {período: (data, atributos)}
    for r in linhas:
        k = tuple(_norm(r[ia[c]]) for c in ka)
        data = (r[ia[dta]] or "") if dta else ""
        per = _periodo(data, tempo["nivel"]) if tempo else (_periodo(data, "ano") if ano_auto else "")
        ids.append((k, per))
        atual = ident.setdefault(k, {}).get(per)
        if atual is None or (data and (not atual[0] or data < atual[0])):  # atributos do lançamento original
            ident[k][per] = (data, {d["key"]: r[ia[d["key"]]] for d in attrs})
    tipo = (spec.get("tipo_a") or a["name"]).strip()[:40] or "Principal"
    return {"man": a, "ka": ka, "attrs": attrs, "dta": dta, "ma": ma, "linhas": linhas, "ia": ia, "ident": ident,
            "ids": ids, "tempo": tempo, "tipo": tipo, "itens": sum(len(v) for v in ident.values())}


def _ligar(pid: str, P: dict, lig: dict, i: int) -> dict:
    b = builder.carregar(pid, lig.get("cubo"))
    if b["id"] == P["man"]["id"]:
        raise ValueError("Um cubo ligado não pode ser o próprio principal")
    db = {d["key"]: d for d in b["dimensions"]}
    mapa = lig.get("chave") or {}
    kb = [mapa.get(k) for k in P["ka"]]
    if any(not k or k not in db for k in kb):
        faltam = [next(d["label"] for d in P["man"]["dimensions"] if d["key"] == k) for k, x in zip(P["ka"], kb) if not x or x not in db]
        raise ValueError(f"No cubo “{b['name']}”, indique o campo correspondente a: {', '.join(faltam)}")
    tempo = P["tempo"]
    dtb = lig.get("tempo") or _data_principal(b)
    if tempo and (not dtb or dtb not in {d["key"] for d in _datas(b)}):
        raise ValueError(f"No cubo “{b['name']}”, escolha a data para juntar pelo tempo")
    mb = [m for m in _medidas_soma(b) if not lig.get("medidas") or m["key"] in lig["medidas"]]
    conformes = {builder_label(d) for d in P["attrs"]} | {_base(d) for d in P["attrs"]}
    attrs_b = [d for d in _atributos(b, set(kb)) if builder_label(d) not in conformes and _base(d) not in conformes and d["key"] != dtb]
    cols = list(dict.fromkeys(kb + [d["key"] for d in attrs_b] + ([dtb] if dtb else []) + [m["column"] for m in mb]))
    linhas = _ler(b, cols)
    ib = {c: j for j, c in enumerate(cols)}
    ident = P["ident"]
    ligadas, orfas, aprox, usados, outro = [], [], 0, set(), []
    for r in linhas:
        k = tuple(_norm(r[ib[c]]) for c in kb)
        cand = ident.get(k)
        if not cand or all(not x for x in k):
            orfas.append(r)
            continue
        data_b = (r[ib[dtb]] or "") if dtb else ""
        if tempo:
            per = _periodo(data_b, tempo["nivel"])
            if per not in cand:
                orfas.append(r)
                outro.append(r)  # o item existe no principal, mas em outro período
                continue
        elif len(cand) == 1:
            per = next(iter(cand))
        else:
            aprox += 1
            anos = sorted(x for x in cand if x)
            validos = [x for x in anos if not data_b or x <= data_b[:4]]
            per = validos[-1] if validos else anos[0] if anos else ""
        usados.add((k, per))
        ligadas.append((r, cand[per][1], (k, per)))
    tipo = (lig.get("tipo") or b["name"]).strip()[:40] or f"Ligado {i + 1}"
    return {"man": b, "kb": kb, "dtb": dtb, "mb": mb, "attrs": attrs_b, "linhas": linhas, "ib": ib, "ligadas": ligadas,
            "orfas": orfas, "outro_periodo": outro, "aprox": aprox, "usados": usados, "tipo": tipo, "comparar": bool(lig.get("comparar"))}


def _carregar(pid: str, spec: dict):
    spec = _normalizar(spec)
    ligs = [x for x in (spec.get("ligados") or []) if x and x.get("cubo")]
    if not ligs:
        raise ValueError("Escolha ao menos um cubo para ligar ao principal")
    if len(ligs) > MAX_LIGADOS:
        raise ValueError(f"No máximo {MAX_LIGADOS} cubos ligados")
    if len({x["cubo"] for x in ligs}) != len(ligs):
        raise ValueError("O mesmo cubo foi escolhido duas vezes")
    P = _principal(pid, spec)
    P["grao"] = spec.get("grao")
    if spec.get("grao") in FATOS:
        from . import fato_geral
        Ls = [fato_geral._ligar(pid, P, x, i) for i, x in enumerate(ligs)]
    else:
        Ls = [_ligar(pid, P, x, i) for i, x in enumerate(ligs)]
    tipos = [P["tipo"].lower()] + [L["tipo"].lower() for L in Ls]
    if len(set(tipos)) != len(tipos):
        raise ValueError("Dê um nome diferente aos lançamentos de cada cubo (ex.: Vantagem, Desconto)")
    if not P["ma"] and not any(L["mb"] for L in Ls):
        raise ValueError("Nenhum dos cubos tem medida de valor para somar")
    return spec, P, Ls


def _brl(v: float) -> str:
    return "R$ " + f"{v:,.2f}".replace(",", "_").replace(".", ",").replace("_", ".")


def _avisos_ligacao(P: dict, Ls: list[dict]) -> list[str]:
    if any("ka" in L for L in Ls):
        from . import fato_geral
        return fato_geral.avisos(P, Ls)
    return _avisos_mistura(P, Ls, P["ids"], P["ka"]) + _avisos_periodo(P, Ls)


def _avisos_mistura(P: dict, Ls: list[dict], ids: list, ka: list[str], tipo: str | None = None, alvo: dict | None = None) -> list[str]:
    """O que a conciliação não mostra: os totais podem conferir mesmo com itens diferentes ligados entre si."""
    avisos = []
    dims = {d["key"]: d for d in P["man"]["dimensions"]}
    na_chave = {_base(dims[k]) for k in ka}
    card_chave = max(dims[k].get("cardinality") or 0 for k in ka)
    vistos = set()
    for d in P["attrs"]:
        b = _base(d)
        if d.get("kind") not in ("dimensao", "degenerada") or b in na_chave or b in vistos or not 1 < (d.get("cardinality") or 0) <= card_chave:
            continue
        com = [L for L in Ls if any(_base(x) == b for x in L["man"]["dimensions"])]
        if not com:
            continue
        vistos.add(b)
        j, por_item = P["ia"][d["key"]], {}
        for r, ident in zip(P["linhas"], ids):
            if ident is not None and r[j] not in BRANCO:
                por_item.setdefault(ident, set()).add(_norm(r[j]))
        mistos = sum(1 for v in por_item.values() if len(v) > 1)
        if por_item and mistos / len(por_item) >= 0.05:
            nome = re.sub(r"\s*\(c[oó]digo\)\s*$", "", d["label"], flags=re.I)
            sem = [L["man"]["name"] for L in Ls if not any(L is x for x in com) and (alvo is None or L is alvo)]
            avisos.append((f"{tipo}: a" if tipo else "A") + f" chave pode estar misturando itens diferentes: em {100 * mistos / len(por_item):.0f}% dos itens, a mesma chave aparece em mais de um valor de “{nome}”. "
                          f"Se a numeração se repete entre eles, inclua “{nome}” na chave."
                          + (f" O cubo {', '.join(sem)} não tem esse campo" + (": nesses itens, o valor dele pode somar mais de um caso. Para separar, atualize a planilha dele com o campo." if alvo is not None else ": tire-o desta junção ou atualize a planilha dele com o campo.") if sem else ""))
    return avisos


def _avisos_periodo(P: dict, Ls: list[dict]) -> list[str]:
    avisos = []
    for L in Ls:
        if L["outro_periodo"]:
            tot = _soma(L["outro_periodo"], L["ib"], L["mb"])
            n = f"{len(L['outro_periodo']):,}".replace(",", ".")
            avisos.append(f"{L['tipo']}: {n} lançamentos têm o item no principal, mas em outro {NOME_NIVEL[P['tempo']['nivel']]}, e ficaram fora por causa da junção pelo tempo"
                          + (" (" + "; ".join(f"{m['label']}: {_brl(tot[m['key']])}" for m in L["mb"]) + ")" if L["mb"] else "") + ".")
    return avisos


def _desenho(P: dict, Ls: list[dict]) -> dict:
    """Como os cubos se ligam, para o desenho: chaves e datas de cada lado, o que ligou e as medidas de cada um."""
    def rot(man, k):
        return next((d["label"] for d in man["dimensions"] if d["key"] == k), k)
    extra = {}
    if P.get("grao") == "fato_principal":
        from . import fato_geral
        extra["fato"] = fato_geral.desenho_fato(P, Ls)
    return extra | {"principal": {"nome": P["man"]["name"], "tipo": P["tipo"], "itens": P["itens"], "linhas": len(P["linhas"]), "medidas": [m["label"] for m in P["ma"]]},
            "ligados": [{"nome": L["man"]["name"], "tipo": L["tipo"], "ligadas": len(L["ligadas"]), "fora": len(L["orfas"]), "medidas": [m["label"] for m in L["mb"]],
                         "p_com": len(P["linhas"]) - len(L["p_sem"]) if "p_sem" in L else None,
                         "chaves": [[rot(P["man"], a), rot(L["man"], b)] for a, b in zip(L.get("ka") or P["ka"], L["kb"])],
                         "tempo": [rot(P["man"], P["tempo"]["dim"]), rot(L["man"], L["dtb"]), NOME_NIVEL[P["tempo"]["nivel"]]] if P["tempo"] else None} for L in Ls]}


# ---------------------------------------------------------------- diagnóstico
def diagnosticar(pid: str, spec: dict) -> dict:
    """Confere a ligação antes de construir: quanto liga, quanto fica de fora e os totais, por cubo."""
    spec, P, Ls = _carregar(pid, spec)
    avisos = []
    fato = spec.get("grao") in FATOS
    if P["itens"] and len(P["linhas"]) / P["itens"] > 20 and not P["tempo"] and not fato:
        avisos.append(f"A chave é fraca: cada item do principal junta em média {len(P['linhas']) / P['itens']:.0f} lançamentos. "
                      "Falta o campo que identifica o item (ex.: o número do empenho, a matrícula).")
    lig = []
    for L in Ls:
        nb = len(L["ligadas"]) + len(L["orfas"])
        ib = L["ib"]
        if nb and len(L["ligadas"]) / nb < 0.9 and not fato:  # na fato geral, ficar de fora é a regra
            dica = " e se as datas caem no mesmo período" if P["tempo"] else ""
            pct = f"{100 * len(L['ligadas']) / nb:.1f}".replace(".", ",")
            avisos.append(f"{L['tipo']}: só {pct}% dos lançamentos encontram correspondente. "
                          f"Confira a chave{dica} e se os cubos cobrem o mesmo período.")
        if nb and L["aprox"] / nb > 0.5:
            avisos.append(f"{L['tipo']}: mais da metade das ligações foi feita pelo ano mais recente (o número se repete em "
                          "anos diferentes). Se houver o ano, inclua-o na chave ou junte pelo tempo.")
        lig.append({"name": L["man"]["name"], "tipo": L["tipo"], "rows": nb, "ligadas": len(L["ligadas"]), "fora": len(L["orfas"]),
                    "pct_ligadas": round(100 * len(L["ligadas"]) / nb, 2) if nb else 0,
                    "totais": _soma([r for r, *_ in L["ligadas"]] + L["orfas"], ib, L["mb"]),
                    "totais_ligados": _soma([r for r, *_ in L["ligadas"]], ib, L["mb"]),
                    "totais_fora": _soma(L["orfas"], ib, L["mb"]), "por_aproximacao": L["aprox"],
                    "itens_sem_ligacao": L.get("sem_itens", P["itens"] - len(L["usados"])),
                    "p_com": len(P["linhas"]) - len(L["p_sem"]) if fato else None,
                    "exemplos_fora": [{k: r[ib[k]] for k in L["kb"]} for r in L["orfas"][:10]],
                    "dimensoes": [d["label"] for d in L["attrs"]], "nomes": L.get("nomes") or [],
                    "medidas": [m["label"] for m in L["mb"]]})
    avisos += _avisos_ligacao(P, Ls)
    out = {"desenho": _desenho(P, Ls), "principal": {"name": P["man"]["name"], "tipo": P["tipo"], "rows": len(P["linhas"]),
                         "totais": _soma(P["linhas"], P["ia"], P["ma"]), "itens": P["itens"],
                         "medidas": [m["label"] for m in P["ma"]]},
           "ligados": lig, "avisos": avisos, "tempo": P["tempo"],
           "chave": [next(d["label"] for d in P["man"]["dimensions"] if d["key"] == k) for k in P["ka"]],
           "dimensoes_comuns": [d["label"] for d in P["attrs"]]}
    if len(lig) == 1:  # compatibilidade (dois cubos)
        out["ligado"] = lig[0]
        out["principal"]["empenhos"] = P["itens"]
        out["principal"]["empenhos_sem_ligacao"] = lig[0]["itens_sem_ligacao"]
        out["dimensoes_do_ligado"] = lig[0]["dimensoes"]
        out["medidas"] = out["principal"]["medidas"] + lig[0]["medidas"]
    return out


# ---------------------------------------------------------------- construção
class _Colunas:
    def __init__(self):
        self.cab, self.mapping, self._cab, self._key = [], [], set(), set()
        self.de, self.origem = None, {}  # de que cubo vem cada campo (para o desenho)

    def add(self, label, papel, grupo=None, parte=None, editor=True):
        lab, n = label, 2
        while lab.lower() in self._cab:
            lab, n = f"{label} ({n})", n + 1
        self._cab.add(lab.lower())
        k, n = _chave(lab), 2
        base = k
        derivadas = (lambda x: {x + "_key"} | {f"{x}_{n}" for n in SUFIXOS}) if papel == "tempo" else (lambda x: set())
        # a data gera <chave>_ano, <chave>_mes etc. no cubo: esses nomes ficam reservados
        while k in self._key or derivadas(k) & self._key:
            k, n = f"{base}_{n}", n + 1
        self._key.add(k)
        self._key |= derivadas(k)
        self.cab.append(lab)
        if self.de:
            self.origem[lab] = self.de
        self.mapping.append({"coluna": lab, "key": k, "label": lab, "papel": papel, "editor": editor, "grupo": grupo, "parte": parte})
        return lab


def _rotulos_medidas(P, Ls):
    """Rótulo de cada medida; se o mesmo nome aparece em dois cubos, acrescenta o assunto."""
    itens = [(P["tipo"], m) for m in P["ma"]] + [(L["tipo"], m) for L in Ls for m in L["mb"]]
    cont = {}
    for _t, m in itens:
        cont[m["label"].lower()] = cont.get(m["label"].lower(), 0) + 1
    return {(t, m["key"]): (m["label"] if cont[m["label"].lower()] == 1 else f"{m['label']} — {t}") for t, m in itens}


def _attrs_principal(C: _Colunas, P: dict):
    C.de = P["tipo"]
    mapa = _mapa_por_key(P["man"])
    for d in P["attrs"]:
        m = mapa.get(d["key"]) or {}
        papel = "tempo" if d.get("kind") == "tempo" else "degenerada" if d.get("kind") == "degenerada" else "dimensao"
        C.add(d["label"], papel, m.get("grupo"), m.get("parte"), editor=d.get("kind") != "chave")


def _attrs_ligado(C: _Colunas, L: dict, prefixar: bool):
    C.de = L["tipo"]
    mapa = _mapa_por_key(L["man"])
    for d in L["attrs"]:
        m = mapa.get(d["key"]) or {}
        t = L["tipo"].lower()
        lab = f"{d['label']} ({t})" if prefixar else d["label"]
        grupo = (f"{m['grupo']} ({t})" if prefixar else m["grupo"]) if m.get("grupo") else None
        C.add(lab, "degenerada" if d.get("kind") == "degenerada" else "dimensao", grupo, m.get("parte"))


def _num(v):
    return f"{float(v or 0):.6f}"


def _finalizar(pid, spec, P, Ls, C, linhas_csv, grao, rot, extras) -> dict:
    a = P["man"]
    nome = (spec.get("name") or " × ".join([a["name"]] + [L["man"]["name"] for L in Ls]))[:120]
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    w.writerow(C.cab)
    for linha in linhas_csv:
        w.writerow(linha)
    # tudo o que depende das linhas lidas é calculado antes; depois elas são soltas, porque construir o cubo
    # também precisa de memória (com 1 milhão de lançamentos seriam alguns GB ao mesmo tempo)
    origem_a = _soma(P["linhas"], P["ia"], P["ma"])
    origens = [(_soma([r for r, *_ in L["ligadas"]] + L["orfas"], L["ib"], L["mb"]), _soma(L["orfas"], L["ib"], L["mb"])) for L in Ls]
    lig = [{"tipo": L["tipo"], "cubo": {"id": L["man"]["id"], "name": L["man"]["name"]}, "ligadas": len(L["ligadas"]),
            "fora": len(L["orfas"]), "por_aproximacao": L["aprox"], "itens_sem_ligacao": L.get("sem_itens", P["itens"] - len(L["usados"]))} for L in Ls]
    desenho, avisos = _desenho(P, Ls), _avisos_ligacao(P, Ls)
    for x in [P, *Ls]:
        for k in ("linhas", "ids", "ident", "ligadas", "orfas", "outro_periodo", "p_sem", "gp", "liga", "usados", "_info", "_vindo", "_tot", "_n", "_datas", "_vals", "_tots"):
            x.pop(k, None)
    conteudo = buf.getvalue().encode("utf-8")
    buf.close()
    man = builder.propor_cubo(pid, nome, "integrado.csv", conteudo,
                              origem={"tipo": "integrado", "principal": a["id"], "ligados": [L["man"]["id"] for L in Ls]})
    del conteudo
    man = builder.construir(pid, man["id"], C.mapping)
    keys = {x["coluna"]: x["key"] for x in C.mapping}
    # rótulos de Ano/Mês de cada data
    rot_tempo = {keys[c]: f for c, f in extras["tempos"].items() if c in keys}
    for d in man["dimensions"]:
        if d.get("papel_tempo") in rot_tempo and d["nivel"] != "periodo":
            d["label"] = rot_tempo[d["papel_tempo"]](d["nivel_nome"])
    medidas_cubo = {tk: keys[lab] for tk, lab in rot.items()}
    contagens = {keys[c] for c in extras["contagens"]}
    for x in man["measures"]:
        if x["key"] == "lancamentos":
            x["label"] = extras["rotulo_linhas"]
        if x["key"] in contagens:
            x["format"] = "number"
    if extras.get("saldo"):
        la, lb = extras["saldo"]
        man["measures"].insert(len(rot), {"key": "saldo", "label": f"Saldo ({la} − {lb})", "agg": "sum_expr",
                                           "expr": [keys[la], "-", keys[lb]], "format": "currency"})
    for x in man["measures"]:  # valor do item ligado, repetido em cada linha do principal: conta uma vez por item
        por = (extras.get("distintas") or {}).get(x["label"])
        if por and x["agg"] == "sum":
            x.update(agg="sum_distinct", por=keys[por])
    from .query import _sql_medida, registrar
    sql_de = {x["key"]: _sql_medida(x) for x in man["measures"]}
    con = registrar(sqlite3.connect(builder.pasta(pid, man["id"]) / man["storage"]["file"]))
    try:
        no_cubo = {k: round(con.execute(f"SELECT {sql_de[k]} FROM fato").fetchone()[0] or 0, 2) for k in medidas_cubo.values()}
        em_comum = []
        if grao == "chave":
            for L, cnt in zip(Ls, extras["contagens"]):
                pares = [(P["tipo"], m) for m in P["ma"]] + [(L["tipo"], m) for m in L["mb"]]
                cols = [medidas_cubo[(t, m["key"])] for t, m in pares]
                r = con.execute("SELECT COUNT(*)" + "".join(f', COALESCE(SUM("{c}"),0)' for c in cols) +
                                f' FROM fato WHERE "{keys[cnt]}" > 0').fetchone()
                em_comum.append({"tipo": L["tipo"], "chaves": r[0],
                                 "totais": {rot[(t, m["key"])]: round(v, 2) for (t, m), v in zip(pares, r[1:])}})
    finally:
        con.close()
    conc = []
    for m in P["ma"]:
        k = medidas_cubo[(P["tipo"], m["key"])]
        conc.append({"cubo": P["tipo"], "medida": rot[(P["tipo"], m["key"])], "origem": origem_a[m["key"]], "no_cubo": no_cubo[k],
                     "fora": 0.0, "ok": abs(origem_a[m["key"]] - no_cubo[k]) < 0.01})
    for L, (origem, fora) in zip(Ls, origens):
        for m in L["mb"]:
            k = medidas_cubo[(L["tipo"], m["key"])]
            conc.append({"cubo": L["tipo"], "medida": rot[(L["tipo"], m["key"])], "origem": origem[m["key"]], "no_cubo": no_cubo[k],
                         "fora": fora[m["key"]], "ok": abs(origem[m["key"]] - no_cubo[k] - fora[m["key"]]) < 0.01})
    man["integracao"] = {
        "principal": {"id": a["id"], "name": a["name"], "tipo": P["tipo"]},
        "ligados": [{"id": L["man"]["id"], "name": L["man"]["name"], "tipo": L["tipo"]} for L in Ls],
        "chave": P["ka"], "tempo": P["tempo"], "grao": grao, "itens": P["itens"], "ligacao": lig, "conciliacao": conc,
        "origem_campos": C.origem | {lab: t for (t, _k), lab in rot.items()}, "desenho": desenho, "avisos": avisos,
        "em_comum": em_comum or None, "situacoes": extras.get("situacoes"),
        "chaves_datamart": extras.get("chaves_datamart"),
        "regra": extras.get("regra") or (f"Item = chave do {P['tipo'].lower()}" + (f" + {NOME_NIVEL[P['tempo']['nivel']]}" if P["tempo"] else "") +
                  ". Lançamento ligado sem correspondente no principal fica fora e é conciliado."),
    }
    if len(Ls) == 1:  # compatibilidade (dois cubos)
        man["integracao"]["ligado"] = man["integracao"]["ligados"][0]
        if em_comum:
            man["integracao"]["em_comum"] = {"chaves": em_comum[0]["chaves"], "totais": em_comum[0]["totais"]}
    builder._gravar_json(builder.pasta(pid, man["id"]) / "manifest.json", man)
    return man


def construir_integrado(pid: str, spec: dict) -> dict:
    """grao "chave" (padrão): uma linha por item (chave [+ período]) com a soma de cada cubo.
    grao "lancamento": uma linha por lançamento de origem, com "Tipo de lançamento"."""
    spec, P, Ls = _carregar(pid, spec)
    if spec.get("grao") in FATOS:
        from . import fato_geral
        man = (fato_geral.construir_principal if spec["grao"] == "fato_principal" else fato_geral.construir)(pid, spec, P, Ls)
    else:
        man = _por_lancamento(pid, spec, P, Ls) if spec.get("grao") == "lancamento" else _por_chave(pid, spec, P, Ls)
    man["integracao"]["spec"] = spec  # permite refazer quando um dos cubos recebe dados novos
    builder._gravar_json(builder.pasta(pid, man["id"]) / "manifest.json", man)
    return man


# ---------------------------------------------------------------- atualização
def _partes(man: dict) -> set[str]:
    i = man.get("integracao") or {}
    return {x.get("id") for x in [i.get("principal"), i.get("ligado"), *(i.get("ligados") or [])] if isinstance(x, dict)}


def refazer(pid: str, cid: str) -> dict:
    """Refaz o MESMO cubo integrado com os dados atuais dos cubos de origem. Monta à parte, confere a
    conciliação e os campos e só então troca; se algo não bater, o atual fica como está."""
    velho = builder.carregar(pid, cid)
    spec = (velho.get("integracao") or {}).get("spec")
    if not spec:
        raise ValueError("feito numa versão anterior, que não guardava a configuração da junção")
    novo = construir_integrado(pid, spec | {"name": velho["name"]})
    de, para = builder.pasta(pid, novo["id"]), builder.pasta(pid, cid)
    try:
        ruins = [c["medida"] for c in novo["integracao"]["conciliacao"] if not c["ok"]]
        if ruins:
            raise ValueError("a conciliação não bateu em " + ", ".join(ruins))
        sumiram = {x["key"] for k in ("dimensions", "measures") for x in velho[k]} - {x["key"] for k in ("dimensions", "measures") for x in novo[k]}
        if sumiram:
            raise ValueError("perderia campos que os painéis podem usar: " + ", ".join(sorted(sumiram)))
        with builder.LOCK:
            builder.manter_editor(novo, velho)
            novo.update({k: velho[k] for k in ("id", "created_at", "status", "approved_at", "approved_by") if k in velho})
            os.replace(de / novo["storage"]["file"], para / novo["storage"]["file"])
            os.replace(de / "source.csv", para / "source.csv")
            builder._gravar_json(para / "manifest.json", novo)
    finally:
        shutil.rmtree(de, ignore_errors=True)
    return novo


def refazer_dependentes(pid: str, cid: str) -> list[dict]:
    """Integrados que usam o cubo (em cadeia). O que não puder ser refeito fica marcado como desatualizado."""
    out, fila, vistos = [], [cid], {cid}
    while fila:
        base = fila.pop(0)
        for c in builder.listar(pid):
            if c["id"] in vistos or not c["integrado"]:
                continue
            man = builder.carregar(pid, c["id"])
            if base not in _partes(man):
                continue
            vistos.add(c["id"])
            fila.append(c["id"])
            r = {"id": c["id"], "nome": c["name"], "ok": True}
            try:
                refazer(pid, c["id"])
            except Exception as e:  # noqa: BLE001 - um integrado com problema não desfaz a atualização do assunto
                r |= {"ok": False, "motivo": str(e)[:300]}
                man["desatualizado"] = {"desde": builder._agora(), "motivo": r["motivo"]}
                builder._gravar_json(builder.pasta(pid, c["id"]) / "manifest.json", man)
            out.append(r)
    return out


def _col_competencia(C, P, tempos):
    lab = C.add("Data de referência", "tempo")  # início do período (dia, mês ou ano) do item
    tempos[lab] = lambda nt: f"{nt} de referência"


def _saldo(P, Ls, rot):
    if len(Ls) == 1 and Ls[0]["comparar"] and len(P["ma"]) == 1 and len(Ls[0]["mb"]) == 1:
        return (rot[(P["tipo"], P["ma"][0]["key"])], rot[(Ls[0]["tipo"], Ls[0]["mb"][0]["key"])])
    return None


def _por_chave(pid, spec, P, Ls) -> dict:
    ta = P["tipo"].lower()
    nivel = (P["tempo"] or {}).get("nivel")
    rot = _rotulos_medidas(P, Ls)
    C = _Colunas()
    tempos, contagens = {}, []
    if P["tempo"]:
        _col_competencia(C, P, tempos)
    _attrs_principal(C, P)
    for d in P["attrs"]:
        if d.get("kind") == "tempo":
            tempos[d["label"]] = (lambda nt, t=ta: f"{nt} ({t})")
    comparar = len(Ls) == 1 and Ls[0]["comparar"] and bool(P["ma"]) and bool(Ls[0]["mb"])
    varios = len(Ls) > 1
    for L in Ls:
        tb = L["tipo"].lower()
        C.de = L["tipo"]
        C.add(f"Situação ({tb})" if comparar else f"Tem {tb}?", "dimensao")
        if not P["tempo"]:
            pri, ult = C.add(f"Primeira data ({tb})", "tempo"), C.add(f"Última data ({tb})", "tempo")
            tempos[pri] = (lambda nt, t=tb: f"{nt} da primeira data ({t})")
            tempos[ult] = (lambda nt, t=tb: f"{nt} da última data ({t})")
        _attrs_ligado(C, L, prefixar=varios)
    for m in P["ma"]:
        C.add(rot[(P["tipo"], m["key"])], "medida")
    for L in Ls:
        for m in L["mb"]:
            C.add(rot[(L["tipo"], m["key"])], "medida")
        C.de = L["tipo"]
        contagens.append(C.add(f"Nº de {_plural(L['tipo'])}", "medida"))

    # totais por item (chave [+ período]) de cada cubo
    tot_a = {}
    for r, ident in zip(P["linhas"], P["ids"]):
        t = tot_a.setdefault(ident, {m["key"]: 0.0 for m in P["ma"]})
        for m in P["ma"]:
            t[m["key"]] += float(r[P["ia"][m["column"]]] or 0)
    for L in Ls:
        L["_tot"], L["_n"], L["_datas"], L["_vals"] = {}, {}, {}, {}
        ib = L["ib"]
        for r, _atr, ident in L["ligadas"]:
            t = L["_tot"].setdefault(ident, {m["key"]: 0.0 for m in L["mb"]})
            for m in L["mb"]:
                t[m["key"]] += float(r[ib[m["column"]]] or 0)
            L["_n"][ident] = L["_n"].get(ident, 0) + 1
            d = (r[ib[L["dtb"]]] or "") if L["dtb"] else ""
            if d and d[:1].isdigit():
                lo, hi = L["_datas"].get(ident, (d, d))
                L["_datas"][ident] = (min(lo, d), max(hi, d))
            for dd in L["attrs"]:
                L["_vals"].setdefault(ident, {}).setdefault(dd["key"], set()).add(r[ib[dd["key"]]])

    pa = _participio(ta)
    sit_cont, linhas = {}, []
    for chave_id, pers in P["ident"].items():
        for per, (_data, atr) in pers.items():
            ident = (chave_id, per)
            va = tot_a.get(ident, {})
            linha = [_inicio_periodo(per, nivel)] if P["tempo"] else []
            linha += [atr.get(d["key"]) if atr.get(d["key"]) is not None else "" for d in P["attrs"]]
            for L in Ls:
                tb, pb = L["tipo"].lower(), _participio(L["tipo"])
                vb = L["_tot"].get(ident)
                if comparar:
                    e = round(va.get(P["ma"][0]["key"], 0.0), 2)
                    lv = round((vb or {}).get(L["mb"][0]["key"], 0.0), 2)
                    if not vb:
                        sit = f"Não {pb}" if pb else f"Sem {tb}"
                    elif abs(e - lv) < 0.005:
                        sit = f"{(pb or tb).capitalize()} total"
                    elif lv < e:
                        sit = f"{(pb or tb).capitalize()} parcialmente"
                    else:
                        sit = f"{(pb or tb).capitalize()} acima do {pa or ta}"
                    sit_cont[sit] = sit_cont.get(sit, 0) + 1
                else:
                    sit = "Sim" if vb else "Não"
                linha.append(sit)
                if not P["tempo"]:
                    lo, hi = L["_datas"].get(ident, ("", ""))
                    linha += [lo, hi]
                for dd in L["attrs"]:
                    vs = (L["_vals"].get(ident) or {}).get(dd["key"])
                    linha.append(f"(sem {tb})" if not vs else (next(iter(vs)) if len(vs) == 1 else VARIOS))
            linha += [_num(va.get(m["key"])) for m in P["ma"]]
            for L in Ls:
                vb = L["_tot"].get(ident) or {}
                linha += [_num(vb.get(m["key"])) for m in L["mb"]] + [str(L["_n"].get(ident, 0))]
            linhas.append(linha)
    rotulo_linhas = f"Nº de {_plural(ta)}" if not P["tempo"] else f"Nº de {ta} × {NOME_NIVEL[nivel]}"
    return _finalizar(pid, spec, P, Ls, C, linhas, "chave", rot,
                      {"tempos": tempos, "contagens": contagens, "saldo": _saldo(P, Ls, rot) if comparar else None,
                       "rotulo_linhas": rotulo_linhas, "situacoes": sit_cont or None})


def _por_lancamento(pid, spec, P, Ls) -> dict:
    ta = P["tipo"].lower()
    nivel = (P["tempo"] or {}).get("nivel")
    rot = _rotulos_medidas(P, Ls)
    C = _Colunas()
    tempos = {}
    C.add("Tipo de lançamento", "dimensao")
    C.add("Data do lançamento", "tempo")
    tempos["Data do lançamento"] = lambda nt: f"{nt} do lançamento"
    if P["tempo"]:
        _col_competencia(C, P, tempos)
    _attrs_principal(C, P)
    for d in P["attrs"]:
        if d.get("kind") == "tempo":
            tempos[d["label"]] = (lambda nt, t=ta: f"{nt} ({t})")
    varios = len(Ls) > 1
    for L in Ls:
        _attrs_ligado(C, L, prefixar=varios)
    for m in P["ma"]:
        C.add(rot[(P["tipo"], m["key"])], "medida")
    for L in Ls:
        for m in L["mb"]:
            C.add(rot[(L["tipo"], m["key"])], "medida")
    linhas = []
    ia, dta = P["ia"], P["dta"]
    for r, (_k, per) in zip(P["linhas"], P["ids"]):
        linha = [P["tipo"], (r[ia[dta]] if dta else "") or ""]
        if P["tempo"]:
            linha.append(_inicio_periodo(per, nivel))
        linha += [r[ia[d["key"]]] if r[ia[d["key"]]] is not None else "" for d in P["attrs"]]
        for L in Ls:
            linha += [SEM] * len(L["attrs"])
        linha += [_num(r[ia[m["column"]]]) for m in P["ma"]]
        for L in Ls:
            linha += ["0"] * len(L["mb"])
        linhas.append(linha)
    for j, L in enumerate(Ls):
        ib = L["ib"]
        for r, atr, (_k, per) in L["ligadas"]:
            linha = [L["tipo"], (r[ib[L["dtb"]]] if L["dtb"] else "") or ""]
            if P["tempo"]:
                linha.append(_inicio_periodo(per, nivel))
            linha += [atr.get(d["key"]) if atr.get(d["key"]) is not None else "" for d in P["attrs"]]
            for jj, L2 in enumerate(Ls):
                linha += ([r[ib[d["key"]]] if r[ib[d["key"]]] is not None else "" for d in L["attrs"]] if jj == j else [SEM] * len(L2["attrs"]))
            linha += ["0"] * len(P["ma"])
            for jj, L2 in enumerate(Ls):
                linha += ([_num(r[ib[m["column"]]]) for m in L["mb"]] if jj == j else ["0"] * len(L2["mb"]))
            linhas.append(linha)
    tipos = " + ".join([ta] + [L["tipo"].lower() for L in Ls])
    return _finalizar(pid, spec, P, Ls, C, linhas, "lancamento", rot,
                      {"tempos": tempos, "contagens": [], "saldo": _saldo(P, Ls, rot), "rotulo_linhas": f"Lançamentos ({tipos})"})


__all__ = ["sugerir", "diagnosticar", "construir_integrado"]
