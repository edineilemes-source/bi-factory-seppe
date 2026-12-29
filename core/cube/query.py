"""Consultas ao cubo: agregação segura e linhas para o Editor Visual.

Identificadores de SQL vêm somente do manifesto (validados por expressão
regular); valores de filtros são sempre parâmetros.
"""
from __future__ import annotations

import sqlite3

from .builder import KEY, carregar, pasta

LIMITE_EDITOR = 200_000


class _SomaPor:
    """SOMA_POR(chave, valor): soma o valor uma vez por chave. Ex.: o valor do empenho está em cada um dos
    seus pagamentos, mas conta uma vez só no total."""
    def __init__(self):
        self.v = {}

    def step(self, chave, valor):
        if valor:
            self.v[chave] = valor

    def finalize(self):
        return sum(self.v.values())


def registrar(con: sqlite3.Connection) -> sqlite3.Connection:
    con.create_aggregate("SOMA_POR", 2, _SomaPor)
    return con


def _sql_medida(m: dict) -> str:
    agg = m.get("agg")
    if agg == "sum":
        return f'SUM("{m["column"]}")'
    if agg == "sum_distinct":
        return f'SOMA_POR("{m["por"]}", "{m["column"]}")'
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
    return registrar(sqlite3.connect(f"file:{db}?mode=ro", uri=True))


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
        # todas as dimensões, inclusive as de muitos valores (contrato, empenho): usadas pela
        # "pergunta do gráfico", que é executada no servidor e não carrega o cubo inteiro no navegador
        "allDimensions": [{"key": d["key"], "label": d["label"], "kind": d.get("kind"), "group": d.get("group"),
                           "part": d.get("part"), "cardinality": d.get("cardinality"), **({"virtual": True} if d.get("virtual") else {})}
                          for d in man["dimensions"] + _virtuais(man) if d.get("kind") != "chave"],
    }


# ---------------------------------------------------------------- pergunta do gráfico
LIMITE_PERGUNTA = 5000
MAX_MEDIDAS = 8


def _virtuais(man: dict) -> list[dict]:
    """Dimensões calculadas na hora, sem reconstruir o cubo:
    "Mês (jan–dez)" de cada data (para comparar anos mês a mês: eixo = mês, séries = ano)
    e "Dia (1–31)"."""
    out = []
    for d in man["dimensions"]:
        if d.get("nivel"):  # cubo com dim_tempo: esses períodos já são atributos da dimensão Tempo
            continue
        if d.get("kind") == "tempo" and d["key"].endswith("_mes"):
            base = d["key"][:-4]
            ano = next((x for x in man["dimensions"] if x["key"] == base + "_ano"), None)
            sufixo = (" " + ano["label"][3:].strip()) if ano and ano["label"].lower().startswith("ano ") else ""
            out.append({"key": base + "_mesdoano", "label": "Mês (jan–dez)" + sufixo, "kind": "tempo", "virtual": True,
                        "sql": f"CASE WHEN length(\"{base}\") >= 7 THEN substr(\"{base}\", 6, 2) ELSE '(sem data)' END",
                        "cardinality": 12, "source": d.get("source")})
            out.append({"key": base + "_diadomes", "label": "Dia (1–31)" + sufixo, "kind": "tempo", "virtual": True,
                        "sql": f"CASE WHEN length(\"{base}\") >= 10 THEN substr(\"{base}\", 9, 2) ELSE '(sem data)' END",
                        "cardinality": 31, "source": d.get("source")})
    return out


def _com_virtuais(con: sqlite3.Connection, man: dict) -> None:
    v = _virtuais(man)
    if v:  # a view temporária "fato" tem precedência sobre main.fato nesta conexão
        con.execute("CREATE TEMP VIEW fato AS SELECT *, " + ", ".join(f'{x["sql"]} AS "{x["key"]}"' for x in v) + " FROM main.fato")
DEMAIS = "Demais"
SEP = "\x1f"


def _medidas_pergunta(man: dict, especs: list) -> list[dict]:
    """Medida + cálculo escolhidos no editor → expressão SQL segura e rótulo.
    calc: measure (agregação do manifesto) · avg (média por lançamento) · count (lançamentos)
          · distinct (quantidade distinta de uma ou mais dimensões). share=True → % do total."""
    mmap = {m["key"]: m for m in man["measures"]}
    dmap = {d["key"]: d for d in man["dimensions"] + _virtuais(man)}
    out = []
    for i, e in enumerate(especs or []):
        if not isinstance(e, dict):
            raise ValueError("Medida da pergunta inválida")
        calc = e.get("calc") or "measure"
        if calc in ("measure", "avg"):
            m = mmap.get(e.get("key"))
            if not m:
                raise ValueError(f"Medida inexistente: {e.get('key')}")
            if calc == "avg":
                if m["agg"] != "sum":
                    raise ValueError(f"Média só para medidas somáveis: {m['label']}")
                sql, rot, fmt, adit = f'AVG("{m["column"]}")', "Média de " + m["label"], m.get("format", "currency"), False
            else:
                sql, rot, fmt, adit = _sql_medida(m), m["label"], m.get("format", "currency"), m["agg"] in ("sum", "count", "sum_expr")
        elif calc == "count":
            sql, rot, fmt, adit = "COUNT(*)", "Lançamentos", "number", True
        elif calc == "distinct":
            de = [d for d in (e.get("of") or []) if d in dmap]
            if not de or len(de) != len(e.get("of") or []):
                raise ValueError("Escolha a(s) dimensão(ões) a contar")
            sql = "COUNT(DISTINCT " + (f'"{de[0]}"' if len(de) == 1 else " || '\x1f' || ".join(f'COALESCE("{d}",\'\')' for d in de)) + ")"
            rot = "Nº de " + dmap[de[0]]["label"] + (" (por " + ", ".join(dmap[d]["label"] for d in de[1:]) + ")" if len(de) > 1 else "")
            fmt, adit = "number", False
        else:
            raise ValueError(f"Cálculo desconhecido: {calc}")
        rotulo = str(e.get("label") or "").strip()[:80] or rot
        out.append({"id": f"m{i}", "sql": sql, "label": rotulo + (" (% do total)" if e.get("share") and not e.get("label") else ""),
                    "format": "percent" if e.get("share") else fmt, "share": bool(e.get("share")), "aditiva": adit})
    if not out:
        raise ValueError("Escolha ao menos uma medida")
    return out


def perguntar(project_id: str, cube_id: str, p: dict, exigir_aprovado: bool = True) -> dict:
    """Executa a pergunta de um gráfico sobre o cubo, no servidor.

    p = {"measures":[{"key","calc","of","share","label"}], "groupBy":[dims], "splitBy": dim|None,
         "filters":{dim:[valores]}, "sort":{"by": "m0"|dim, "desc": bool}, "skipBlank": bool,
         "limit":{"n": int, "desc": bool (maiores/menores), "within":[dims], "target": "rows"|"series", "others": bool}}

    - splitBy vira série (cor) no gráfico; com limite e target "series", ficam as N séries de
      maior total e o restante vira "Demais".
    - limite "dentro de cada" (within ⊂ groupBy) usa ROW_NUMBER() por partição.
    - código com descrição na mesma dimensão volta com a descrição em <dim>__desc.
    Qualquer dimensão do cubo pode ser usada (inclusive as de muitos valores, como contrato)."""
    man = carregar(project_id, cube_id)
    if not man.get("storage"):
        raise ValueError("Cubo ainda não construído")
    if exigir_aprovado and man.get("status") != "aprovado":
        raise PermissionError("Cubo ainda não aprovado para uso em produtos")
    p = p if isinstance(p, dict) else {}
    dmap = {d["key"]: d for d in man["dimensions"] + _virtuais(man)}
    grupo = [d for d in (p.get("groupBy") or []) if d]
    split = p.get("splitBy") or None
    for d in grupo + ([split] if split else []) + list((p.get("filters") or {}).keys()):
        if d not in dmap:
            raise ValueError(f"Dimensão inexistente: {d}")
    if split in grupo:
        raise ValueError("A dimensão das séries não pode ser a mesma do eixo")
    meds = _medidas_pergunta(man, p.get("measures"))
    if len(meds) > MAX_MEDIDAS:
        raise ValueError(f"No máximo {MAX_MEDIDAS} valores por gráfico")
    lim = p.get("limit") or {}
    n = int(lim.get("n") or 0)
    if n < 0 or n > 1000:
        raise ValueError("Limite deve estar entre 1 e 1000")
    within = [d for d in (lim.get("within") or []) if d]
    if any(d not in grupo for d in within):
        raise ValueError("'Dentro de cada' precisa ser uma das dimensões do eixo")
    if within and len(within) >= len(grupo):
        raise ValueError("'Dentro de cada' precisa deixar ao menos uma dimensão para ranquear")
    target = lim.get("target") or ("series" if split and not within else "rows")
    # maiores/menores do limite é independente da ordem de exibição do eixo
    srt = p.get("sort") or {}
    ldesc = bool(lim["desc"]) if "desc" in lim else not (srt.get("by") and srt.get("desc") is False)
    others = bool(lim.get("others"))
    dims = grupo + ([split] if split else [])

    # descrição junto do código (ex.: UG 0524S → nome da UG)
    desc_de = {}
    for d in dims:
        dd = dmap[d]
        if dd.get("part") == "codigo" and dd.get("group"):
            irma = next((x for x in man["dimensions"] if x.get("group") == dd["group"] and x.get("part") == "descricao"), None)
            if irma and irma["key"] not in dims:
                desc_de[d] = irma["key"]

    where, params = [], []
    for d, vals in (p.get("filters") or {}).items():
        vals = [str(v) for v in (vals if isinstance(vals, list) else [vals])][:500]
        if vals:
            where.append(f'"{d}" IN ({",".join("?" * len(vals))})')
            params += vals

    # "Ignorar em branco": tira do eixo/séries os valores não informados (ex.: empenho sem contrato)
    if p.get("skipBlank"):
        for d in dims:
            where.append(f'COALESCE("{d}", \'\') NOT IN (\'\', ?, ?)')
            params += ["(não informado)", "(sem data)"]

    def _w(extra=None, extra_params=()):
        w = where + ([extra] if extra else [])
        return (" WHERE " + " AND ".join(w)) if w else "", params + list(extra_params)

    sel_m = [f'{m["sql"]} AS "{m["id"]}"' for m in meds]
    sel_d = [f'"{d}"' for d in dims] + [f'MAX("{v}") AS "{d}__desc"' for d, v in desc_de.items()]
    sort = p.get("sort") or {}
    sort_by = sort.get("by") if sort.get("by") in [m["id"] for m in meds] + dims else None
    desc = bool(sort.get("desc", True))
    m0 = meds[0]["id"]
    aviso = []
    con = _conectar(man)
    _com_virtuais(con, man)
    try:
        def run(sql, prm):
            return [dict(zip([c[0] for c in cur.description], r)) for cur in [con.execute(sql, prm)] for r in cur.fetchall()]

        gb = (" GROUP BY " + ", ".join(f'"{d}"' for d in dims)) if dims else ""
        tops = None
        if split and n and target == "series":
            ws, pr = _w()
            tops = [r[split] for r in run(f'SELECT "{split}", {meds[0]["sql"]} AS v FROM fato{ws} GROUP BY "{split}" ORDER BY v {"DESC" if ldesc else "ASC"} LIMIT {n}', pr)]
            ws, pr = _w(f'"{split}" IN ({",".join("?" * len(tops))})' if tops else "0", tops)
            rows = run(f'SELECT {", ".join(sel_d + sel_m)} FROM fato{ws}{gb} ORDER BY ' +
                       (", ".join(f'"{d}"' for d in grupo) + ", " if grupo else "") + f'"{m0}" DESC LIMIT {LIMITE_PERGUNTA}', pr)
            if others and tops:
                ws, pr = _w(f'"{split}" NOT IN ({",".join("?" * len(tops))})', tops)
                gb2 = (" GROUP BY " + ", ".join(f'"{d}"' for d in grupo)) if grupo else ""
                sd = [f'"{d}"' for d in grupo] + [f'MAX("{v}") AS "{d}__desc"' for d, v in desc_de.items() if d in grupo]
                extra = run(f'SELECT {", ".join(sd + sel_m)} FROM fato{ws}{gb2}', pr)
                for r in extra:
                    r[split] = DEMAIS
                rows += [r for r in extra if any(r.get(m["id"]) for m in meds)]
        elif n and within:
            part = ", ".join(f'"{d}"' for d in within)
            ordem = f'"{sort_by}"' if sort_by in dims else (next(m["sql"] for m in meds if m["id"] == (sort_by or m0)))
            ws, pr = _w()
            sql = (f'SELECT * FROM (SELECT {", ".join(sel_d + sel_m)}, ROW_NUMBER() OVER (PARTITION BY {part} '
                   f'ORDER BY {ordem} {"DESC" if ldesc else "ASC"}) AS _rn FROM fato{ws}{gb}) WHERE _rn <= {n} '
                   f'ORDER BY {part}, _rn LIMIT {LIMITE_PERGUNTA}')
            rows = run(sql, pr)
            for r in rows:
                r.pop("_rn", None)
            if others:
                if all(m["aditiva"] and not m["share"] for m in meds):
                    tot = run(f'SELECT {part}, {", ".join(sel_m)} FROM fato{ws} GROUP BY {part}', pr)
                    soma = {}
                    for r in rows:
                        k = tuple(r[d] for d in within)
                        soma.setdefault(k, {m["id"]: 0 for m in meds})
                        for m in meds:
                            soma[k][m["id"]] += r[m["id"]] or 0
                    resto = [d for d in dims if d not in within]
                    for t in tot:
                        k = tuple(t[d] for d in within)
                        dif = {m["id"]: (t[m["id"]] or 0) - soma.get(k, {}).get(m["id"], 0) for m in meds}
                        if any(abs(v) > 1e-9 for v in dif.values()):
                            rows.append({**{d: t[d] for d in within}, **{d: DEMAIS for d in resto}, **dif})
                    rows.sort(key=lambda r: tuple(str(r[d]) for d in within))
                else:
                    aviso.append("“Demais” não é calculado dentro de cada grupo para contagens distintas, médias ou %.")
        else:
            ws, pr = _w()
            if n:
                ordem = sort_by or m0
                rows = run(f'SELECT {", ".join(sel_d + sel_m)} FROM fato{ws}{gb} ORDER BY "{ordem}" {"DESC" if ldesc else "ASC"} LIMIT {n}', pr)
                if others and len(dims) == 1 and rows:
                    d = dims[0]
                    vals = [r[d] for r in rows]
                    ws2, pr2 = _w(f'"{d}" NOT IN ({",".join("?" * len(vals))})', vals)
                    extra = run(f'SELECT {", ".join(sel_m)} FROM fato{ws2}', pr2)
                    if extra and any(extra[0].get(m["id"]) for m in meds):
                        rows.append({d: DEMAIS, **extra[0]})
                elif others:
                    aviso.append("“Demais” só é calculado quando o eixo tem uma dimensão.")
            else:
                ordem = (f'"{sort_by}" {"DESC" if desc else "ASC"}' if sort_by else
                         (", ".join(f'"{d}"' for d in dims) if dims else ""))
                rows = run(f'SELECT {", ".join(sel_d + sel_m)} FROM fato{ws}{gb}' + (f" ORDER BY {ordem}" if ordem else "") +
                           f" LIMIT {LIMITE_PERGUNTA + 1}", pr)
        truncado = len(rows) > LIMITE_PERGUNTA
        rows = rows[:LIMITE_PERGUNTA]
        if any(m["share"] for m in meds):
            ws, pr = _w()
            tot = run(f'SELECT {", ".join(sel_m)} FROM fato{ws}', pr)[0]
            for m in meds:
                if m["share"]:
                    t = tot[m["id"]] or 0
                    for r in rows:
                        r[m["id"]] = (r[m["id"]] or 0) / t if t else None
    finally:
        con.close()
    return {"dimensions": [{"key": d, "label": dmap[d]["label"], "desc": desc_de.get(d) and f"{d}__desc",
                            "kind": dmap[d].get("kind")} for d in dims],
            "groupBy": grupo, "splitBy": split,
            "measures": [{"id": m["id"], "label": m["label"], "format": m["format"]} for m in meds],
            "rows": rows, "truncated": truncado, "series": tops, "warnings": aviso}
