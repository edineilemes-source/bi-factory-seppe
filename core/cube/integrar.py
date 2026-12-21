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
    ma, mb = _mapa_por_key(a), _mapa_por_key(b)

    def base(d):  # "Unidade gestora (código)" e "Unidade gestora" são a mesma dimensão
        return re.sub(r"\s*\(c[oó]digo\)\s*$", "", builder_label(d))

    def candidatos(man, mapa):
        out = {}
        for d in man["dimensions"]:
            if d.get("kind") not in ("dimensao", "degenerada") or (mapa.get(d["key"]) or {}).get("parte") == "descricao":
                continue  # a chave é o código; a descrição do mesmo grupo não entra
            out.setdefault(base(d), d)
        return out
    ca, cb = candidatos(a, ma), candidatos(b, mb)
    pares = [{"a": ca[k]["key"], "b": cb[k]["key"], "label": ca[k]["label"]} for k in ca if k in cb]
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
    ids_a = []  # identidade (chave, ano) de cada linha do principal, na mesma ordem de linhas_a
    for r in linhas_a:
        k = tuple(_norm(r[ia[c]]) for c in ka)
        data = (r[ia[dta]] or "") if dta else ""
        ano = "" if ano_na_chave else (data[:4] if re.match(r"\d{4}", data or "") else "")
        ids_a.append((k, ano))
        atual = ident.setdefault(k, {}).get(ano)
        if atual is None or (data and (not atual[0] or data < atual[0])):  # atributos do lançamento original
            ident[k][ano] = (data, {d["key"]: r[ia[d["key"]]] for d in attrs_a})

    conformes = {builder_label(d) for d in attrs_a} | {re.sub(r"\s*\(c[oó]digo\)\s*$", "", builder_label(d)) for d in attrs_a}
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
        ligadas.append((r, cand[ano][1], cand[ano][0], (k, ano)))
    return {"ident": ident, "ids_a": ids_a,
            "a": a, "b": b, "pares": pares, "ma": ma, "mb": mb, "dta": dta, "dtb": dtb, "attrs_a": attrs_a, "attrs_b": attrs_b,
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
    """Constrói o cubo integrado. grao="chave" (padrão): uma linha por empenho, com o total do
    principal e o total do ligado daquela mesma chave. grao="lancamento": uma linha por lançamento."""
    if (spec.get("grao") or "chave") == "chave":
        return _construir_por_chave(pid, spec)
    return _construir_por_lancamento(pid, spec)


def _construir_por_lancamento(pid: str, spec: dict) -> dict:
    """Fato de eventos: uma linha por lançamento de origem (Tipo de lançamento)."""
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
    for r, atr, _data_a, _id in L["ligadas"]:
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
                         "grao": "lancamento",
                         "regra": f"Cada linha de origem entra uma vez. {tipo_b} sem {tipo_a.lower()} fica fora e é conciliada."}
    builder._gravar_json(builder.pasta(pid, man["id"]) / "manifest.json", man)
    return man


PARTICIPIO = {"empenho": "empenhado", "liquidação": "liquidado", "liquidacao": "liquidado", "pagamento": "pago",
              "empenhos": "empenhado", "liquidações": "liquidado", "pagamentos": "pago"}


def _participio(w: str) -> str | None:
    return PARTICIPIO.get(w.strip().lower())


def _plural(w: str) -> str:
    w = w.strip().lower()
    if w.endswith("ção"):
        return w[:-3] + "ções"
    return w if w.endswith("s") else w + "s"


def _construir_por_chave(pid: str, spec: dict) -> dict:
    """Fato por chave (ex.: uma linha por empenho):
    - total do principal da chave (todas as linhas do empenho: original, reforços, anulações);
    - total do ligado da MESMA chave (todas as liquidações daquele empenho; 0 se não houver);
    - saldo, situação (não liquidado / parcial / total / acima), nº de lançamentos ligados,
      data do primeiro e do último lançamento ligado;
    - dimensões do principal (UG, contrato, data do empenho) e, do ligado, só o que é único na chave
      (ex.: credor) — se variar, "(vários)"; sem lançamento ligado, "(sem <ligado>)".
    O ligado sem principal não entra (é conciliado à parte)."""
    L = _ligar(pid, spec)
    a, b, ma, mb = L["a"], L["b"], L["ma"], L["mb"]
    ia, ib = L["ia"], L["ib"]
    tipo_a = (spec.get("tipo_a") or a["name"]).strip()[:40] or "Principal"
    tipo_b = (spec.get("tipo_b") or b["name"]).strip()[:40] or "Ligado"
    ta, tb = tipo_a.lower(), tipo_b.lower()
    pa, pb = _participio(ta), _participio(tb)
    rot_a = {m["key"]: (spec.get("rotulos") or {}).get(m["key"]) or m["label"] for m in ma}
    rot_b = {m["key"]: (spec.get("rotulos") or {}).get(m["key"]) or m["label"] for m in mb}
    mapa_a, mapa_b = _mapa_por_key(a), _mapa_por_key(b)

    # totais por chave
    tot_a, tot_b, n_b, datas_b, vals_b = {}, {}, {}, {}, {}
    for r, ident in zip(L["linhas_a"], L["ids_a"]):
        t = tot_a.setdefault(ident, {m["key"]: 0.0 for m in ma})
        for m in ma:
            t[m["key"]] += float(r[ia[m["column"]]] or 0)
    dtb = L["dtb"]
    for r, _atr, _da, ident in L["ligadas"]:
        t = tot_b.setdefault(ident, {m["key"]: 0.0 for m in mb})
        for m in mb:
            t[m["key"]] += float(r[ib[m["column"]]] or 0)
        n_b[ident] = n_b.get(ident, 0) + 1
        d = (r[ib[dtb]] or "") if dtb else ""
        if d and d[:1].isdigit():
            lo, hi = datas_b.get(ident, (d, d))
            datas_b[ident] = (min(lo, d), max(hi, d))
        for dd in L["attrs_b"]:
            vals_b.setdefault(ident, {}).setdefault(dd["key"], set()).add(r[ib[dd["key"]]])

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

    for d in L["attrs_a"]:
        m = mapa_a.get(d["key"]) or {}
        papel = "tempo" if d.get("kind") == "tempo" else "degenerada" if d.get("kind") == "degenerada" else "dimensao"
        col(d["label"], papel, m.get("grupo"), m.get("parte"), editor=d.get("kind") != "chave")
    col(f"Situação ({tb})", "dimensao")
    col_pri = col(f"Primeira data ({tb})", "tempo")
    col_ult = col(f"Última data ({tb})", "tempo")
    for d in L["attrs_b"]:
        m = mapa_b.get(d["key"]) or {}
        col(d["label"], "dimensao", m.get("grupo"), m.get("parte"))
    for m in ma:
        col(rot_a[m["key"]], "medida")
    for m in mb:
        col(rot_b[m["key"]], "medida")
    col_n = col(f"Nº de {_plural(tb)}", "medida")

    def num(v):
        return f"{float(v or 0):.6f}"

    sem = f"(sem {tb})"
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    w.writerow(cab)
    m0a, m0b = ma[0]["key"], mb[0]["key"]
    sit_cont = {}
    for chave_id, anos in L["ident"].items():
        for ano, (_data, atr) in anos.items():
            ident = (chave_id, ano)
            va, vb = tot_a.get(ident, {}), tot_b.get(ident)
            e, l = round(va.get(m0a, 0.0), 2), round((vb or {}).get(m0b, 0.0), 2)
            if not vb:
                sit = f"Não {pb}" if pb else f"Sem {tb}"
            elif abs(e - l) < 0.005:
                sit = f"{(pb or tb).capitalize()} total"
            elif l < e:
                sit = f"{(pb or tb).capitalize()} parcialmente"
            else:
                sit = f"{(pb or tb).capitalize()} acima do {pa or ta}"
            sit_cont[sit] = sit_cont.get(sit, 0) + 1
            lo, hi = datas_b.get(ident, ("", ""))
            linha = [atr.get(d["key"]) if atr.get(d["key"]) is not None else "" for d in L["attrs_a"]]
            linha += [sit, lo, hi]
            for dd in L["attrs_b"]:
                vs = (vals_b.get(ident) or {}).get(dd["key"])
                linha.append(sem if not vs else (next(iter(vs)) if len(vs) == 1 else "(vários)"))
            linha += [num(va.get(m["key"])) for m in ma] + [num((vb or {}).get(m["key"])) for m in mb] + [str(n_b.get(ident, 0))]
            w.writerow(linha)

    nome = (spec.get("name") or f"{a['name']} × {b['name']}")[:120]
    man = builder.propor_cubo(pid, nome, "integrado.csv", buf.getvalue().encode("utf-8"),
                              origem={"tipo": "integrado", "principal": a["id"], "ligado": b["id"]})
    man = builder.construir(pid, man["id"], mapping)
    keys_m = {x["coluna"]: x["key"] for x in mapping}
    k_pri, k_ult = keys_m[col_pri], keys_m[col_ult]
    for d in man["dimensions"]:
        if d.get("kind") == "tempo" and re.search(r"_(ano|mes)$", d["key"]):
            nome_t = "Ano" if d["key"].endswith("_ano") else "Mês"
            if d["key"].startswith(k_pri):
                d["label"] = f"{nome_t} da primeira data ({tb})"
            elif d["key"].startswith(k_ult):
                d["label"] = f"{nome_t} da última data ({tb})"
            else:
                d["label"] = f"{nome_t} ({ta})"
    kma = [keys_m[rot_a[m["key"]]] for m in ma]
    kmb = [keys_m[rot_b[m["key"]]] for m in mb]
    for x in man["measures"]:
        if x["key"] == "lancamentos":
            x["label"] = f"Nº de {_plural(ta)}"  # uma linha por chave
        if x["key"] == keys_m[col_n]:
            x["format"] = "number"
    if len(kma) == 1 and len(kmb) == 1:
        man["measures"].insert(len(kma) + len(kmb), {
            "key": "saldo", "label": f"Saldo ({rot_a[ma[0]['key']]} − {rot_b[mb[0]['key']]})", "agg": "sum_expr",
            "expr": [kma[0], "-", kmb[0]], "format": "currency"})

    # conciliação + totais só das chaves presentes nos dois
    fora_b = _soma(L["orfas"], ib, mb)
    origem_a, origem_b = _soma(L["linhas_a"], ia, ma), _soma([r for r, *_ in L["ligadas"]] + L["orfas"], ib, mb)
    con = sqlite3.connect(builder.pasta(pid, man["id"]) / man["storage"]["file"])
    try:
        integ = {k: round(con.execute(f'SELECT COALESCE(SUM("{k}"),0) FROM fato').fetchone()[0], 2) for k in kma + kmb}
        nk = keys_m[col_n]
        comum = con.execute(f'SELECT COUNT(*), ' + ", ".join(f'COALESCE(SUM("{k}"),0)' for k in kma + kmb) +
                            f' FROM fato WHERE "{nk}" > 0').fetchone()
    finally:
        con.close()
    linhas = []
    for m, k in zip(ma, kma):
        linhas.append({"medida": rot_a[m["key"]], "origem": origem_a[m["key"]], "no_cubo": integ[k], "fora": 0.0,
                       "ok": abs(origem_a[m["key"]] - integ[k]) < 0.01})
    for m, k in zip(mb, kmb):
        linhas.append({"medida": rot_b[m["key"]], "origem": origem_b[m["key"]], "no_cubo": integ[k], "fora": fora_b[m["key"]],
                       "ok": abs(origem_b[m["key"]] - integ[k] - fora_b[m["key"]]) < 0.01})
    rot_comum = [rot_a[m["key"]] for m in ma] + [rot_b[m["key"]] for m in mb]
    man["integracao"] = {
        "principal": {"id": a["id"], "name": a["name"], "tipo": tipo_a},
        "ligado": {"id": b["id"], "name": b["name"], "tipo": tipo_b},
        "chave": L["pares"], "grao": "chave",
        "ligacao": {"ligadas": len(L["ligadas"]), "fora": len(L["orfas"]), "por_aproximacao": L["aprox"],
                    "empenhos": L["identidades"], "empenhos_sem_ligacao": L["identidades"] - L["identidades_ligadas"]},
        "conciliacao": linhas,
        "em_comum": {"chaves": comum[0], "totais": {r: round(v, 2) for r, v in zip(rot_comum, comum[1:])}},
        "situacoes": sit_cont,
        "regra": (f"Uma linha por {ta}: total {pa or 'do principal'} e total {pb or 'do ligado'} da mesma chave. "
                  f"{tipo_b} sem {ta} fica fora e é conciliada."),
    }
    builder._gravar_json(builder.pasta(pid, man["id"]) / "manifest.json", man)
    return man


__all__ = ["sugerir", "diagnosticar", "construir_integrado"]
