"""Comparar um cubo com uma planilha de conferência, sem gravar nada de nenhum dos dois.

Reconhece pelo nome quais colunas da planilha são chaves (número do empenho, da liquidação), valores e data, e
compara: total, com/sem cada chave, mês a mês e chave a chave. Mostra onde está a diferença, não só quanto é.
A linha "Totais" da planilha não entra na soma; ela é comparada à soma das linhas.
"""
from __future__ import annotations

import math
import re

from . import casar
from .builder import carregar
from .integrar import BRANCO, _norm
from .profile import numero
from .query import _conectar, _sql_medida
from .tempo import data_ou_periodo

GENERICAS = {"numero", "n", "no", "num", "nr", "codigo", "cod", "valor", "vlr", "vl", "total"}
MAX_LISTA = 5000


def _palavras(s: str) -> frozenset:
    s = re.sub(r"\s+—\s.*$|\(.*?\)", "", s.replace("º", "").replace("°", ""))
    return frozenset(p for p in casar._palavras(s).split() if p not in GENERICAS)


def _achar(coluna: str, opcoes: list[dict]) -> str | None:
    p = _palavras(coluna)
    return next((o["key"] for o in opcoes if p and _palavras(o["label"]) == p), None)


def _soma(vs) -> float:
    return round(math.fsum(vs), 2)


def comparar(pid: str, cid: str, arquivo: str, cab: list[str], linhas: list[list[str]], op: dict | None = None) -> dict:
    op = op or {}
    man = carregar(pid, cid)
    if not man.get("storage"):
        raise ValueError("Construa o cubo antes de comparar")
    dims = [{"key": d["key"], "label": d["label"]} for d in man["dimensions"] if d.get("kind") in ("dimensao", "degenerada")]
    meds = sorted(({"key": m["key"], "label": m["label"], "agg": m["agg"]} for m in man["measures"] if m["agg"] in ("sum", "sum_distinct")), key=lambda m: m["agg"] != "sum")
    tempos = [d for d in man["dimensions"] if d.get("kind") == "tempo" and not d.get("virtual")]
    anos_dim = [{"key": d["key"], "label": d["label"]} for d in tempos if d["key"].endswith("_ano")]
    validas = {"": None} | {x["key"]: x for x in dims + meds}
    papeis = {}
    for c in cab:
        k = (op.get("colunas") or {}).get(c)
        if k is None:
            k = _achar(c, meds) or _achar(c, dims) or ""
        if k not in validas:
            raise ValueError(f"Campo inexistente no cubo: {k}")
        papeis[c] = k if k and k not in papeis.values() else ""
    mk = {m["key"] for m in meds}
    valores = [(j, papeis[c]) for j, c in enumerate(cab) if papeis[c] in mk]
    chaves = [(j, papeis[c]) for j, c in enumerate(cab) if papeis[c] and papeis[c] not in mk]
    rot = {x["key"]: x["label"] for x in dims + meds}

    declarado, corpo = {}, []
    for r in linhas:
        if any(_norm(x) in ("total", "totais", "totalgeral") for x in r):
            declarado = {k: numero(r[j]) for j, k in valores}
        else:
            corpo.append(r)
    jd = next((j for j, c in enumerate(cab) if "data" in casar._palavras(c).split() and any(len(data_ou_periodo(r[j]) or "") == 10 for r in corpo[-200:] + corpo[:200])), None)
    datas = [data_ou_periodo(r[jd]) or "" for r in corpo] if jd is not None else [""] * len(corpo)
    cont = {}
    for d in datas:
        if d:
            cont[d[:4]] = cont.get(d[:4], 0) + 1
    dim_ano = op.get("dim_ano") if op.get("dim_ano") in {a["key"] for a in anos_dim} else anos_dim[0]["key"] if anos_dim else None
    ano = str(op["ano"]) if op.get("ano") is not None else next(iter(cont)) if len(cont) == 1 else ""
    base = {"arquivo": arquivo, "linhas": len(corpo), "ano": ano, "dim_ano": dim_ano, "dims_ano": anos_dim, "papeis": papeis, "colunas": cab,
            "campos": dims + meds, "cubo": man["name"], "com_data": sum(cont.values()), "medidas": []}
    if not valores:
        return base | {"aviso": "Nenhuma coluna de valor foi reconhecida. Diga, na lista abaixo, qual coluna corresponde a qual medida do cubo."}

    onde, prm = (f' WHERE "{dim_ano}" = ?', [ano]) if ano and dim_ano else ("", [])
    con = _conectar(man)
    agg = {m["key"]: _sql_medida(next(x for x in man["measures"] if x["key"] == m["key"])) for m in meds}
    dim_mes = dim_ano[:-4] + "_mes" if dim_ano else None
    if dim_mes not in {d["key"] for d in tempos}:
        dim_mes = None
    brancos = ", ".join("'" + b + "'" for b in BRANCO if b is not None)
    vazio = lambda k: f'COALESCE("{k}", \'\') IN ({brancos})'  # noqa: E731

    def do_cubo(grupo: list[str], extra: str = "") -> dict:
        """{chave normalizada: (texto, nº de linhas, [valores])}"""
        cols = "".join(f'"{g}", ' for g in grupo)
        sql = f"SELECT {cols}COUNT(*), " + ", ".join(agg[k] for _j, k in valores) + " FROM fato" + onde
        if extra:
            sql += (" AND " if onde else " WHERE ") + extra
        out = {}
        for r in con.execute(sql + (" GROUP BY " + ", ".join(f'"{g}"' for g in grupo) if grupo else ""), prm):
            v = ["" if x in BRANCO else str(x) for x in r[:len(grupo)]]
            k = tuple(_norm(x) for x in v)
            a = out.get(k)
            n, vs = r[len(grupo)], [x or 0 for x in r[len(grupo) + 1:]]
            out[k] = (v, n, vs) if a is None else (a[0], a[1] + n, [x + y for x, y in zip(a[2], vs)])
        return out

    # chaves com a normalização do cubo; "4.0" e "4" são o mesmo número
    limpa = lambda x: "" if x in BRANCO else re.sub(r"^(\d+)\.0+$", r"\1", str(x))  # noqa: E731
    ks = [[limpa(r[j]) for j, _k in chaves] for r in corpo]
    vals = [[round(numero(r[j]) or 0.0, 2) for j, _k in valores] for r in corpo]

    def do_arquivo(idx: list[int], filtro=None) -> dict:
        g = {}
        for n, (k, v) in enumerate(zip(ks, vals)):
            if filtro is None or filtro(n):
                t = [k[i] for i in idx]
                g.setdefault(tuple(_norm(x) for x in t), (t, []))[1].append(v)
        return {k: (t, len(vs), [math.fsum(x[i] for x in vs) for i in range(len(valores))]) for k, (t, vs) in g.items()}

    try:
        nada = lambda: ([], 0, [0.0] * len(valores))  # noqa: E731
        ta, tc = do_arquivo([]).get((), nada()), do_cubo([]).get((), nada())
        composicao = []
        for i, (_j, k) in enumerate(chaves):
            for nome, com in ((f"Com {rot[k]}", True), (f"Sem {rot[k]}", False)):
                a = do_arquivo([], lambda n: bool(ks[n][i]) == com).get((), nada())
                composicao.append((nome, a, do_cubo([], ("NOT " if com else "") + vazio(k)).get((), nada())))
        # datas: quando só as linhas sem uma das chaves têm data, compara os meses só entre elas dos dois lados
        meses, so_sem = [], None
        if dim_mes and base["com_data"]:
            sem = base["com_data"] / len(corpo) < 0.99
            if sem:
                so_sem = next((i for i in range(len(chaves)) if sum(bool(ks[n][i]) != bool(datas[n]) for n in range(len(corpo))) >= 0.99 * len(corpo)), None)
            if not sem or so_sem is not None:
                g = {}
                for d, v in zip(datas, vals):
                    if d:
                        g.setdefault(d[:7], []).append(v)
                ma = {(_norm(m),): ([m], len(v), [math.fsum(x[i] for x in v) for i in range(len(valores))]) for m, v in g.items()}
                mc = do_cubo([dim_mes], vazio(chaves[so_sem][1]) if so_sem is not None else "")
                meses = [((ma.get(k) or mc[k])[0][0], ma.get(k, nada()), mc.get(k, nada())) for k in sorted({*ma, *mc})]
        grupos = [[i] for i in range(len(chaves))] + ([list(range(len(chaves)))] if len(chaves) > 1 else [])
        niveis = [(" + ".join(rot[chaves[i][1]] for i in g), do_arquivo(g), do_cubo([chaves[i][1] for i in g])) for g in grupos]
    finally:
        con.close()

    for q, (_j, k) in enumerate(valores):
        par = lambda nome, a, c: {"nome": nome, "n_arquivo": a[1], "n_cubo": c[1], "arquivo": round(a[2][q], 2), "cubo": round(c[2][q], 2), "dif": round(c[2][q] - a[2][q], 2)}  # noqa: E731,B023
        nv = []
        for nome, a, c in niveis:
            iguais, difs, val_ig = 0, [], []
            for x in {*a, *c}:
                va, vc = a.get(x), c.get(x)
                p = par(" · ".join(t or "(vazio)" for t in (va or vc)[0]), va or nada(), vc or nada())
                if va and vc and abs(p["dif"]) < 0.01:
                    iguais += 1
                    val_ig.append(p["arquivo"])
                else:
                    difs.append(p | {"onde": "nos dois" if va and vc else "só na planilha" if va else "só no cubo"})
            difs.sort(key=lambda p: -abs(p["dif"]))
            nv.append({"nome": nome, "iguais": iguais, "valor_igual": _soma(val_ig), "diferentes": sum(1 for p in difs if p["onde"] == "nos dois"),
                       "so_planilha": sum(1 for p in difs if p["onde"] == "só na planilha"), "so_cubo": sum(1 for p in difs if p["onde"] == "só no cubo"),
                       "lista": difs[:MAX_LISTA], "cortada": len(difs) > MAX_LISTA})
        base["medidas"].append({"coluna": next(c for c, x in papeis.items() if x == k), "medida": rot[k], "declarado": declarado.get(k),
                                "total": par("Total", ta, tc), "composicao": [par(*x) for x in composicao], "meses": [par(*x) for x in meses],
                                "meses_de": f"só lançamentos sem {rot[chaves[so_sem][1]]}, porque na planilha só eles têm data" if so_sem is not None else None, "niveis": nv})
    return base


__all__ = ["comparar"]
