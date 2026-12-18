"""Cubo integrado: junta dois cubos de assuntos diferentes (datamarts) numa fato só.

Exemplo: Empenho (principal) + Liquidação (ligado), pela chave do empenho.

Regras (para os totais nunca se perderem nem dobrarem):
- Cada linha de origem entra UMA vez na fato nova, com "Tipo de lançamento" (Empenho / Liquidação).
  Não há junção linha a linha (que repetiria o empenhado para cada liquidação).
- A linha do cubo ligado herda as dimensões do principal pela chave (UG, contrato, data do empenho...).
  Dimensões iguais nos dois (mesmo nome) ficam só do principal: são as dimensões em comum.
- Linha do cubo ligado sem correspondente no principal (liquidação sem empenho) NÃO entra; é contada
  e somada na conciliação, nunca descartada em silêncio.
- Pode haver linha do principal sem correspondente (empenho não liquidado).
- Se o número se repete em anos diferentes no principal (numeração recomeça a cada ano) e a chave não
  tem o ano, a linha ligada vai para o empenho do ano mais recente que não seja posterior à data dela;
  essas ligações são contadas como "por aproximação".
- Conciliação gravada no manifesto: total de origem = total integrado (+ fora da ligação).
"""
from __future__ import annotations

import csv
import io
import re
import sqlite3

from . import builder
from .profile import chave as _chave

SEM = "(não se aplica)"
NI = "(não informado)"


def _con(man: dict) -> sqlite3.Connection:
    if not man.get("storage"):
        raise ValueError(f"O cubo “{man.get('name')}” ainda não foi construído")
    return sqlite3.connect(f"file:{builder.pasta(man['project_id'], man['id']) / man['storage']['file']}?mode=ro", uri=True)


def _norm(v) -> str:
    """Normaliza a chave: sem espaços, sem zeros à esquerda em números, sem caixa."""
    s = re.sub(r"\s+", "", str(v if v is not None else "")).lower()
    return s.lstrip("0") or ("0" if s else "") if s.isdigit() else s


def _data_principal(man: dict) -> str | None:
    """Coluna de data completa (não Ano/Mês) do cubo."""
    for d in man["dimensions"]:
        if d.get("kind") == "tempo" and not re.search(r"_(ano|mes)$", d["key"]):
            return d["key"]
    return None


def _mapa_por_key(man: dict) -> dict:
    return {m["key"]: m for m in man.get("mapping") or []}


def _atributos(man: dict, excluir: set[str]) -> list[dict]:
    """Dimensões levadas ao cubo integrado (sem Ano/Mês, que são refeitos a partir da data)."""
    out = []
    for d in man["dimensions"]:
        if d["key"] in excluir or re.search(r"_(ano|mes)$", d["key"]) and d.get("kind") == "tempo":
            continue
        if d.get("kind") in ("dimensao", "degenerada", "derivada", "chave", "tempo"):
            out.append(d)
    return out


def _medidas_soma(man: dict) -> list[dict]:
    return [m for m in man["measures"] if m.get("agg") == "sum"]


def sugerir(pid: str, principal: str, ligado: str) -> dict:
    """Chaves sugeridas (mesmo nome/grupo nos dois cubos) e o que cada cubo oferece."""
    a, b = builder.carregar(pid, principal), builder.carregar(pid, ligado)
    na = {builder_label(d): d["key"] for d in a["dimensions"]}
    pares = []
    for d in b["dimensions"]:
        if d.get("kind") in ("dimensao", "degenerada") and builder_label(d) in na:
            ka = na[builder_label(d)]
            da = next(x for x in a["dimensions"] if x["key"] == ka)
            if da.get("kind") in ("dimensao", "degenerada"):
                pares.append({"a": ka, "b": d["key"], "label": da["label"]})
    # o "código" é a chave; descrições do mesmo grupo não entram como chave
    ma, mb = _mapa_por_key(a), _mapa_por_key(b)
    pares = [p for p in pares if (ma.get(p["a"]) or {}).get("parte") != "descricao" and (mb.get(p["b"]) or {}).get("parte") != "descricao"]
    # prioridade: a dimensão com nome do assunto do principal (ex.: Empenho) primeiro
    pares.sort(key=lambda p: 0 if re.search(r"empenho|n[uú]mero", p["label"], re.I) else 1)

    def resumo(m):
        return {"id": m["id"], "name": m["name"], "rows": (m.get("storage") or {}).get("rows"),
                "dimensions": [{"key": d["key"], "label": d["label"], "kind": d.get("kind"), "cardinality": d.get("cardinality")}
                               for d in m["dimensions"]],
                "measures": [{"key": x["key"], "label": x["label"]} for x in _medidas_soma(m)]}
    return {"principal": resumo(a), "ligado": resumo(b), "chave": pares}


def builder_label(d: dict) -> str:
    return re.sub(r"\s+", " ", str(d.get("label") or "")).strip().lower()


def _ler(man: dict, cols: list[str]) -> list[tuple]:
    con = _con(man)
    try:
        return con.execute("SELECT " + ", ".join(f'"{c}"' for c in cols) + " FROM fato").fetchall()
    finally:
        con.close()


def _preparar(pid: str, spec: dict):
    a = builder.carregar(pid, spec.get("principal"))
    b = builder.carregar(pid, spec.get("ligado"))
    if a["id"] == b["id"]:
        raise ValueError("Escolha dois cubos diferentes")
    pares = [p for p in (spec.get("chave") or []) if p.get("a") and p.get("b")]
    if not pares:
        raise ValueError("Escolha a chave que liga os dois cubos (ex.: Número do empenho)")
    da, db = {d["key"]: d for d in a["dimensions"]}, {d["key"]: d for d in b["dimensions"]}
    for p in pares:
        if p["a"] not in da or p["b"] not in db:
            raise ValueError("Chave inexistente em um dos cubos")
    ma = [m for m in _medidas_soma(a) if not spec.get("medidas_a") or m["key"] in spec["medidas_a"]]
    mb = [m for m in _medidas_soma(b) if not spec.get("medidas_b") or m["key"] in spec["medidas_b"]]
    if not ma or not mb:
        raise ValueError("Cada cubo precisa de ao menos uma medida de valor")
    return a, b, pares, ma, mb


def _ligar(pid: str, spec: dict):
    """Lê as duas fatos e liga cada linha do cubo ligado a um empenho do principal."""
    a, b, pares, ma, mb = _preparar(pid, spec)
    dta, dtb = _data_principal(a), _data_principal(b)
    ka, kb = [p["a"] for p in pares], [p["b"] for p in pares]
    ano_na_chave = any(re.search(r"_ano$", k) for k in ka)
    attrs_a = _atributos(a, set())
    cols_a = list(dict.fromkeys(ka + [d["key"] for d in attrs_a] + ([dta] if dta else []) + [m["column"] for m in ma]))
    linhas_a = _ler(a, cols_a)
    ia = {c: i for i, c in enumerate(cols_a)}

    # identidade do empenho = chave (+ ano da data, se a chave não tem o ano)
    ident = {}  # chave normalizada -> {ano: (data, atributos)}
    for r in linhas_a:
        k = tuple(_norm(r[ia[c]]) for c in ka)
        data = (r[ia[dta]] or "") if dta else ""
        ano = "" if ano_na_chave else (data[:4] if re.match(r"\d{4}", data or "") else "")
        atual = ident.setdefault(k, {}).get(ano)
        if atual is None or (data and (not atual[0] or data < atual[0])):  # atributos do lançamento original
            ident[k][ano] = (data, {d["key"]: r[ia[d["key"]]] for d in attrs_a})

    conformes = {builder_label(d) for d in attrs_a}
    attrs_b = [d for d in _atributos(b, set(kb)) if builder_label(d) not in conformes and d["key"] != dtb]
    cols_b = list(dict.fromkeys(kb + [d["key"] for d in attrs_b] + ([dtb] if dtb else []) + [m["column"] for m in mb]))
    linhas_b = _ler(b, cols_b)
    ib = {c: i for i, c in enumerate(cols_b)}
    ligadas, orfas, aprox = [], [], 0
    usados = set()
    for r in linhas_b:
        k = tuple(_norm(r[ib[c]]) for c in kb)
        cand = ident.get(k)
        if not cand or all(not x for x in k):
            orfas.append(r)
            continue
        if len(cand) == 1:
            ano = next(iter(cand))
        else:
            aprox += 1
            data_b = (r[ib[dtb]] or "") if dtb else ""
            anos = sorted(x for x in cand if x)
            validos = [x for x in anos if not data_b or x <= data_b[:4]]
            ano = (validos or anos or [""])[-1]
        usados.add((k, ano))
        ligadas.append((r, cand[ano][1], cand[ano][0]))
    return {"a": a, "b": b, "pares": pares, "ma": ma, "mb": mb, "dta": dta, "dtb": dtb, "attrs_a": attrs_a, "attrs_b": attrs_b,
            "linhas_a": linhas_a, "ia": ia, "ligadas": ligadas, "orfas": orfas, "ib": ib, "aprox": aprox,
            "identidades": sum(len(v) for v in ident.values()), "identidades_ligadas": len(usados)}


def _soma(linhas, idx, medidas):
    return {m["key"]: round(sum(float(r[idx[m["column"]]] or 0) for r in linhas), 2) for m in medidas}


def diagnosticar(pid: str, spec: dict) -> dict:
    """Confere a ligação antes de construir: quanto liga, quanto fica de fora e os totais."""
    L = _ligar(pid, spec)
    ib = L["ib"]
    tot_b = _soma([r for r, *_ in L["ligadas"]] + L["orfas"], ib, L["mb"])
    lig_b = _soma([r for r, *_ in L["ligadas"]], ib, L["mb"])
    orf_b = _soma(L["orfas"], ib, L["mb"])
    exemplos = []
    for r in L["orfas"][:10]:
        exemplos.append({p["b"]: r[ib[p["b"]]] for p in L["pares"]})
    nb = len(L["ligadas"]) + len(L["orfas"])
    avisos = []
    if L["identidades"] and len(L["linhas_a"]) / L["identidades"] > 20:
        avisos.append(f"A chave é fraca: cada item do principal junta em média {len(L['linhas_a']) / L['identidades']:.0f} lançamentos. "
                      "Falta o campo que identifica o item (ex.: o número do empenho).")
    if nb and len(L["ligadas"]) / nb < 0.9:
        avisos.append(f"Só {100 * len(L['ligadas']) / nb:.1f}% dos lançamentos do cubo ligado encontram correspondente. "
                      "Confira a chave e se os dois cubos cobrem o mesmo período.")
    if nb and L["aprox"] / nb > 0.5:
        avisos.append("Mais da metade das ligações foi feita pelo ano mais recente (o número se repete em anos diferentes). "
                      "Se o cubo ligado tiver o ano do empenho, inclua-o na chave.")
    return {
        "avisos": avisos,
        "principal": {"name": L["a"]["name"], "rows": len(L["linhas_a"]), "totais": _soma(L["linhas_a"], L["ia"], L["ma"]),
                      "empenhos": L["identidades"], "empenhos_sem_ligacao": L["identidades"] - L["identidades_ligadas"]},
        "ligado": {"name": L["b"]["name"], "rows": nb, "ligadas": len(L["ligadas"]), "fora": len(L["orfas"]),
                   "pct_ligadas": round(100 * len(L["ligadas"]) / nb, 2) if nb else 0,
                   "totais": tot_b, "totais_ligados": lig_b, "totais_fora": orf_b, "por_aproximacao": L["aprox"],
                   "exemplos_fora": exemplos},
        "chave": [{"a": p["a"], "b": p["b"], "label": next(d["label"] for d in L["a"]["dimensions"] if d["key"] == p["a"])} for p in L["pares"]],
        "dimensoes_comuns": [d["label"] for d in L["attrs_a"]],
        "dimensoes_do_ligado": [d["label"] for d in L["attrs_b"]],
        "medidas": [m["label"] for m in L["ma"]] + [m["label"] for m in L["mb"]],
    }


def construir_integrado(pid: str, spec: dict) -> dict:
    """Gera a fato integrada (uma linha por lançamento de origem), constrói o cubo novo e concilia."""
    L = _ligar(pid, spec)
    a, b, ma, mb = L["a"], L["b"], L["ma"], L["mb"]
    ia, ib = L["ia"], L["ib"]
    tipo_a = (spec.get("tipo_a") or a["name"]).strip()[:40] or "Principal"
    tipo_b = (spec.get("tipo_b") or b["name"]).strip()[:40] or "Ligado"
    rot_a = {m["key"]: (spec.get("rotulos") or {}).get(m["key"]) or m["label"] for m in ma}
    rot_b = {m["key"]: (spec.get("rotulos") or {}).get(m["key"]) or m["label"] for m in mb}
    mapa_a, mapa_b = _mapa_por_key(a), _mapa_por_key(b)

    cab, mapping, usados_cab, usados_key = [], [], set(), set()

    def col(label, papel, grupo=None, parte=None, editor=True):
        lab, n = label, 2
        while lab.lower() in usados_cab:
            lab, n = f"{label} ({n})", n + 1
        usados_cab.add(lab.lower())
        k, n = _chave(lab), 2
        base = k
        while k in usados_key:
            k, n = f"{base}_{n}", n + 1
        usados_key.add(k)
        cab.append(lab)
        mapping.append({"coluna": lab, "key": k, "label": lab, "papel": papel, "editor": editor, "grupo": grupo, "parte": parte})
        return lab

    col("Tipo de lançamento", "dimensao")
    col("Data do lançamento", "tempo")
    for d in L["attrs_a"]:
        m = mapa_a.get(d["key"]) or {}
        papel = "tempo" if d.get("kind") == "tempo" else "degenerada" if d.get("kind") == "degenerada" else "dimensao"
        col(d["label"], papel, m.get("grupo"), m.get("parte"), editor=d.get("kind") != "chave")
    for d in L["attrs_b"]:
        m = mapa_b.get(d["key"]) or {}
        papel = "degenerada" if d.get("kind") == "degenerada" else "dimensao"
        col(d["label"], papel, m.get("grupo"), m.get("parte"))
    for m in ma:
        col(rot_a[m["key"]], "medida")
    for m in mb:
        col(rot_b[m["key"]], "medida")

    def num(v):
        return f"{float(v or 0):.6f}"

    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    w.writerow(cab)
    dta, dtb = L["dta"], L["dtb"]
    for r in L["linhas_a"]:
        linha = [tipo_a, (r[ia[dta]] if dta else "") or ""]
        linha += [r[ia[d["key"]]] if r[ia[d["key"]]] is not None else "" for d in L["attrs_a"]]
        linha += [SEM] * len(L["attrs_b"])
        linha += [num(r[ia[m["column"]]]) for m in ma] + ["0"] * len(mb)
        w.writerow(linha)
    for r, atr, _data_a in L["ligadas"]:
        linha = [tipo_b, (r[ib[dtb]] if dtb else "") or ""]
        linha += [atr.get(d["key"]) if atr.get(d["key"]) is not None else "" for d in L["attrs_a"]]
        linha += [r[ib[d["key"]]] if r[ib[d["key"]]] is not None else "" for d in L["attrs_b"]]
        linha += ["0"] * len(ma) + [num(r[ib[m["column"]]]) for m in mb]
        w.writerow(linha)

    nome = (spec.get("name") or f"{a['name']} + {b['name']}")[:120]
    man = builder.propor_cubo(pid, nome, "integrado.csv", buf.getvalue().encode("utf-8"),
                              origem={"tipo": "integrado", "principal": a["id"], "ligado": b["id"]})
    man = builder.construir(pid, man["id"], mapping)

    # rótulos de tempo: o lançamento e o principal têm cada um o seu Ano/Mês
    keys_m = {x["coluna"]: x["key"] for x in mapping}
    k_lanc = keys_m["Data do lançamento"]
    for d in man["dimensions"]:
        if d.get("kind") == "tempo":
            if d["key"].startswith(k_lanc):
                d["label"] = {"_ano": "Ano do lançamento", "_mes": "Mês do lançamento"}.get(d["key"][len(k_lanc):], d["label"])
            elif re.search(r"_(ano|mes)$", d["key"]):
                d["label"] = ("Ano" if d["key"].endswith("_ano") else "Mês") + " (" + tipo_a.lower() + ")"
    kma = [keys_m[rot_a[m["key"]]] for m in ma]
    kmb = [keys_m[rot_b[m["key"]]] for m in mb]
    for x in man["measures"]:
        if x["key"] == "lancamentos":
            x["label"] = f"Lançamentos ({tipo_a.lower()} + {tipo_b.lower()})"
    if len(kma) == 1 and len(kmb) == 1:
        man["measures"].insert(len(kma) + len(kmb), {
            "key": "saldo", "label": f"Saldo ({rot_a[ma[0]['key']]} − {rot_b[mb[0]['key']]})", "agg": "sum_expr",
            "expr": [kma[0], "-", kmb[0]], "format": "currency"})

    # conciliação: totais de origem × cubo integrado
    diag = {"ligadas": len(L["ligadas"]), "fora": len(L["orfas"]), "por_aproximacao": L["aprox"],
            "empenhos": L["identidades"], "empenhos_sem_ligacao": L["identidades"] - L["identidades_ligadas"]}
    tot_a, tot_b = _soma(L["linhas_a"], ia, ma), _soma([r for r, *_ in L["ligadas"]] + L["orfas"], ib, mb)
    fora_b = _soma(L["orfas"], ib, mb)
    con = sqlite3.connect(builder.pasta(pid, man["id"]) / man["storage"]["file"])
    try:
        integ = {k: round(con.execute(f'SELECT COALESCE(SUM("{k}"),0) FROM fato').fetchone()[0], 2) for k in kma + kmb}
    finally:
        con.close()
    linhas = []
    for m, k in zip(ma, kma):
        linhas.append({"medida": rot_a[m["key"]], "origem": tot_a[m["key"]], "no_cubo": integ[k], "fora": 0.0,
                       "ok": abs(tot_a[m["key"]] - integ[k]) < 0.01})
    for m, k in zip(mb, kmb):
        linhas.append({"medida": rot_b[m["key"]], "origem": tot_b[m["key"]], "no_cubo": integ[k], "fora": fora_b[m["key"]],
                       "ok": abs(tot_b[m["key"]] - integ[k] - fora_b[m["key"]]) < 0.01})
    man["integracao"] = {"principal": {"id": a["id"], "name": a["name"], "tipo": tipo_a},
                         "ligado": {"id": b["id"], "name": b["name"], "tipo": tipo_b},
                         "chave": L["pares"], "ligacao": diag, "conciliacao": linhas,
                         "regra": f"Cada linha de origem entra uma vez. {tipo_b} sem {tipo_a.lower()} fica fora e é conciliada."}
    builder._gravar_json(builder.pasta(pid, man["id"]) / "manifest.json", man)
    return man


__all__ = ["sugerir", "diagnosticar", "construir_integrado"]
