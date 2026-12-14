"""Consultas ao cubo: agregação segura e linhas para o Editor Visual.

Identificadores de SQL vêm somente do manifesto (validados por expressão
regular); valores de filtros são sempre parâmetros.
"""
from __future__ import annotations

import sqlite3

from .builder import KEY, carregar, pasta

LIMITE_EDITOR = 200_000


def _sql_medida(m: dict) -> str:
    agg = m.get("agg")
    if agg == "sum":
        return f'SUM("{m["column"]}")'
    if agg == "count":
        return "COUNT(*)"
    if agg == "sum_expr":
        partes = []
        for t in m["expr"]:
            if t in ("+", "-"):
                partes.append(t)
            elif KEY.fullmatch(t):
                partes.append(f'"{t}"')
            else:
                raise ValueError("Expressão de medida inválida")
        return "SUM(" + " ".join(partes) + ")"
    if agg == "ratio":
        return f'SUM("{m["num"]}")*1.0/NULLIF(SUM("{m["den"]}"),0)'
    raise ValueError("Agregação desconhecida")


def _conectar(man: dict) -> sqlite3.Connection:
    db = pasta(man["project_id"], man["id"]) / man["storage"]["file"]
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    return con


def consultar(project_id: str, cube_id: str, dimensoes=None, medidas=None, filtros=None,
              limite: int = 1000, ordenar_por: str | None = None, desc: bool = True) -> dict:
    man = carregar(project_id, cube_id)
    if not man.get("storage"):
        raise ValueError("Cubo ainda não construído")
    dmap = {d["key"]: d for d in man["dimensions"]}
    mmap = {m["key"]: m for m in man["measures"]}
    dimensoes = list(dimensoes or [])
    medidas = list(medidas or [man["editor"]["default_measure"]])
    for d in dimensoes + list((filtros or {}).keys()):
        if d not in dmap:
            raise ValueError(f"Dimensão inexistente: {d}")
    for m in medidas:
        if m not in mmap:
            raise ValueError(f"Medida inexistente: {m}")
    sel = [f'"{d}"' for d in dimensoes] + [f'{_sql_medida(mmap[m])} AS "{m}"' for m in medidas]
    where, params = [], []
    for d, vals in (filtros or {}).items():
        vals = vals if isinstance(vals, list) else [vals]
        vals = [str(v) for v in vals][:500]
        if vals:
            where.append(f'"{d}" IN ({",".join("?" * len(vals))})')
            params += vals
    sql = "SELECT " + ", ".join(sel) + " FROM fato"
    if where:
        sql += " WHERE " + " AND ".join(where)
    if dimensoes:
        sql += " GROUP BY " + ", ".join(f'"{d}"' for d in dimensoes)
    ordem = ordenar_por if ordenar_por in medidas + dimensoes else (medidas[0] if medidas else None)
    if ordem:
        sql += f' ORDER BY "{ordem}" {"DESC" if desc else "ASC"}'
    limite = max(1, min(int(limite), LIMITE_EDITOR))
    sql += f" LIMIT {limite}"
    con = _conectar(man)
    try:
        linhas = con.execute(sql, params).fetchall()
    finally:
        con.close()
    return {"dimensions": dimensoes, "measures": medidas,
            "rows": [dict(zip(dimensoes + medidas, r)) for r in linhas], "truncated": len(linhas) >= limite}


def linhas_editor(project_id: str, cube_id: str) -> dict:
    """Base agregada no grão das dimensões do editor, em formato colunar compacto.

    Medidas de razão não são somáveis: o editor recebe numerador e denominador
    e recalcula a razão depois de agregar.
    """
    man = carregar(project_id, cube_id)
    if man.get("status") != "aprovado":
        raise PermissionError("Cubo ainda não aprovado para uso em produtos")
    dims = man["editor"]["dimensions"]
    aditivas = [m["key"] for m in man["measures"] if m["agg"] in ("sum", "count", "sum_expr")]
    r = consultar(project_id, cube_id, dims, aditivas, limite=LIMITE_EDITOR, ordenar_por=None)
    colunas = {}
    for d in dims:
        dic, pos, idx = [], {}, []
        for row in r["rows"]:
            v = "" if row[d] is None else str(row[d])
            if v not in pos:
                pos[v] = len(dic)
                dic.append(v)
            idx.append(pos[v])
        colunas[d] = {"dict": dic, "idx": idx}
    return {"cube": {"id": man["id"], "project_id": man["project_id"], "name": man["name"]},
            "model": modelo_editor(man), "count": len(r["rows"]), "truncated": r["truncated"],
            "dimensions": colunas,
            "measures": {m: [round(float(row[m] or 0), 2) for row in r["rows"]] for m in aditivas}}


def modelo_editor(man: dict) -> dict:
    """Contrato que o Editor Visual 8507 recebe (engine.configure)."""
    dmap = {d["key"]: d for d in man["dimensions"]}
    return {
        "id": man["id"], "label": man["name"], "cumulative": False,
        "dimensions": [{"key": k, "label": dmap[k]["label"]} for k in man["editor"]["dimensions"]],
        "scopeDimensions": man["editor"]["scope_dimensions"],
        "measures": [{"key": m["key"], "label": m["label"], "agg": m["agg"],
                      **({"num": m["num"], "den": m["den"]} if m["agg"] == "ratio" else {}),
                      "format": m.get("format", "currency")} for m in man["measures"]],
        "hierarchies": man.get("hierarchies", []),
    }
