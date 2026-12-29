"""Fato geral (data warehouse): uma tabela fato nova que recebe as chaves e as medidas de vários datamarts.

Os cubos de origem não mudam. O principal (ex.: Pago) decide o que entra:
- todo lançamento do principal entra;
- de cada outro datamart só entram os lançamentos que o principal alcança pela chave (ex.: só o empenhado e o
  liquidado que tiveram pagamento). O resto fica fora e aparece na conciliação;
- a ligação não é obrigatória para o principal: pagamento sem liquidação entra como "(sem liquidação)".

Cada datamart tem a SUA chave com o principal (ex.: empenho = número + unidade gestora; liquidação = número da
liquidação + número do empenho). Se a numeração recomeça a cada ano, vale o mesmo ano; se não houver, o ano
anterior mais próximo (restos a pagar).

Grão: uma linha por lançamento de origem, com a data dele. Assim o valor empenhado entra uma vez só, mesmo que o
empenho tenha dez pagamentos, e cada valor aparece no seu próprio mês. Toda linha leva a chave de cada datamart e
as dimensões em comum, o que permite ver empenhado, liquidado e pago do mesmo empenho lado a lado.
"""
from __future__ import annotations

import re

from . import builder
from . import integrar as I


def _data7(d: str) -> str:
    return str(d or "")[:7]


def _ligar(pid: str, P: dict, lig: dict, i: int) -> dict:
    b = builder.carregar(pid, lig.get("cubo"))
    if b["id"] == P["man"]["id"]:
        raise ValueError("Um cubo ligado não pode ser o próprio principal")
    db = {d["key"]: d for d in b["dimensions"]}
    mapa = lig.get("chave") or {}
    ka = [k for k in P["ka"] if mapa.get(k)]
    kb = [mapa[k] for k in ka]
    if not ka or any(k not in db for k in kb):
        raise ValueError(f"No cubo “{b['name']}”, indique ao menos um campo da chave que o liga ao principal")
    tempo, datas = P["tempo"], {d["key"] for d in I._datas(b)}
    dtb = lig.get("tempo") if lig.get("tempo") in datas else I._data_principal(b)
    if tempo and not dtb:
        raise ValueError(f"No cubo “{b['name']}”, escolha a data para juntar pelo tempo")
    mb = [m for m in I._medidas_soma(b) if not lig.get("medidas") or m["key"] in lig["medidas"]]
    comuns = {I._base(d): d["key"] for d in P["attrs"]}
    todos = [d for d in I._atributos(b, set()) if d.get("kind") != "tempo"]
    # o que existe nos dois fica uma vez só, como dimensão em comum; a chave usada também
    proprios = {comuns[I._base(d)]: d["key"] for d in reversed(todos) if I._base(d) in comuns} | dict(zip(ka, kb))
    attrs = [d for d in todos if I._base(d) not in comuns and d["key"] not in kb]
    cols = list(dict.fromkeys(kb + [d["key"] for d in attrs] + list(proprios.values()) + ([dtb] if dtb else []) + [m["column"] for m in mb]))
    linhas = I._ler(b, cols)
    ib = {c: j for j, c in enumerate(cols)}
    com_ano = any(re.search(r"_ano$", k) for k in ka + kb)
    nivel = tempo["nivel"] if tempo else "ano" if (dtb and P["dta"] and not com_ano) else None

    def agrupar(rows, idx, chaves, dt):
        """Grupo (chave, período) de cada linha; None quando falta um pedaço da chave."""
        js, jd, out = [idx[k] for k in chaves], idx[dt] if dt else None, []
        for r in rows:
            k = tuple([I._norm(r[j]) for j in js])
            out.append(None if "" in k else (k, I._periodo(r[jd], nivel) if nivel else ""))
        return out

    gp, gl = agrupar(P["linhas"], P["ia"], ka, P["dta"]), agrupar(linhas, ib, kb, dtb)

    def primeiras(rows, grupos, jd):
        out = {}
        for r, g in zip(rows, grupos):
            if g:
                d = str(r[jd] or "") if jd is not None else ""
                if g not in out or (d and (not out[g] or d < out[g])):
                    out[g] = d
        return out
    fp = primeiras(P["linhas"], gp, P["ia"][P["dta"]] if P["dta"] else None)
    fl = primeiras(linhas, gl, ib[dtb] if dtb else None)

    por_chave = lambda fs: _anos(fs)  # noqa: E731
    anos_l, anos_p, liga, aprox = por_chave(fl), por_chave(fp), {}, set()
    if nivel != "ano" or tempo:
        liga = {g: [g] for g in fp if g in fl}
    else:
        mesmos = [(_data7(fl[g]), _data7(fp[g])) for g in fp if g in fl]
        antes = sum(1 for a, b_ in mesmos if a <= b_) * 2 >= len(mesmos)  # o ligado costuma vir antes (empenho → pago)?
        if antes:  # cada pagamento procura o seu empenho: o do ano, ou o anterior mais próximo
            for k, y in fp:
                op = anos_l.get(k)
                if not op:
                    continue
                y2 = y if y in op else max((x for x in op if x and x < y), default=None) if y else (next(iter(op)) if len(op) == 1 else None)
                if y2 is not None:
                    liga[(k, y)] = [(k, y2)]
                    if y2 != y:
                        aprox.add((k, y2))
        else:  # o ligado vem depois (empenho → liquidações): cada um procura o seu principal
            for k, y in fl:
                op = anos_p.get(k)
                if not op:
                    continue
                y2 = y if y in op else max((x for x in op if x and x < y), default=None)
                if y2 is None:
                    y2 = min((x for x in op if x), default=next(iter(op)))
                liga.setdefault((k, y2), []).append((k, y))
                if y2 != y:
                    aprox.add((k, y))
    usados = {it for its in liga.values() for it in its}
    ligadas, orfas, outro, n_aprox = [], [], [], 0
    for r, g in zip(linhas, gl):
        if g in usados:
            ligadas.append((r, None, g))
            n_aprox += g in aprox
        else:
            orfas.append(r)
            if tempo and g and g[0] in anos_p:
                outro.append(r)
    tipo = (lig.get("tipo") or b["name"]).strip()[:40] or f"Ligado {i + 1}"
    return {"man": b, "ka": ka, "kb": kb, "dtb": dtb, "mb": mb, "attrs": attrs, "proprios": proprios, "linhas": linhas, "ib": ib,
            "gp": gp, "liga": liga, "ligadas": ligadas, "orfas": orfas, "outro_periodo": outro, "aprox": n_aprox, "usados": set(liga),
            "nivel": nivel, "tipo": tipo, "comparar": False, "p_sem": [r for r, g in zip(P["linhas"], gp) if g not in liga],
            "sem_itens": len(set(fp) - set(liga))}


def _anos(grupos) -> dict:
    out: dict = {}
    for k, y in grupos:
        out.setdefault(k, set()).add(y)
    return out


def avisos(P: dict, Ls: list[dict]) -> list[str]:
    out = []
    n = len(P["linhas"])
    fmt = lambda x: f"{x:,}".replace(",", ".")  # noqa: E731
    for L in Ls:
        out += I._avisos_mistura(P, Ls, L["gp"], L["ka"], L["tipo"], L)
        if n and len(L["p_sem"]) / n >= 0.05:
            tot = I._soma(L["p_sem"], P["ia"], P["ma"])
            out.append(f"{P['tipo']} sem {L['tipo'].lower()}: {fmt(len(L['p_sem']))} de {fmt(n)} lançamentos ({100 * len(L['p_sem']) / n:.0f}%) não encontraram {L['tipo'].lower()} pela chave"
                       + (" (" + "; ".join(f"{m['label']}: {I._brl(tot[m['key']])}" for m in P["ma"]) + ")" if P["ma"] else "")
                       + f". Eles entram na fato como “(sem {L['tipo'].lower()})”. Se for mais do que o esperado, confira os campos da chave.")
    return out + I._avisos_periodo(P, Ls)


def construir(pid: str, spec: dict, P: dict, Ls: list[dict]) -> dict:
    ta, SEM, VAR = P["tipo"], I.SEM, I.VARIOS
    ia, dta = P["ia"], P["dta"]
    rot = I._rotulos_medidas(P, Ls)
    pa = [d for d in P["attrs"] if d.get("kind") != "tempo"]
    C = I._Colunas()
    C.add("Tipo de lançamento", "dimensao")
    C.add("Data do lançamento", "tempo")
    chaves = [C.add(f"Chave: {t}", "degenerada", editor=False) for t in [ta] + [L["tipo"] for L in Ls]]
    for L in Ls:
        C.de = L["tipo"]
        C.add(f"Tem {L['tipo'].lower()}?", "dimensao")
    I._attrs_principal(C, P | {"attrs": pa})
    rot_pa = C.cab[-len(pa):] if pa else []
    for d, lab in zip(pa, rot_pa):  # dimensão em comum: diz todos os datamarts que a têm
        C.origem[lab] = " + ".join([ta] + [L["tipo"] for L in Ls if d["key"] in L["proprios"]])
    for L in Ls:
        I._attrs_ligado(C, L, prefixar=len(Ls) > 1)
    for t, ms in [(ta, P["ma"])] + [(L["tipo"], L["mb"]) for L in Ls]:
        for m in ms:
            C.add(rot[(t, m["key"])], "medida")

    txt = lambda v: "" if v is None else v  # noqa: E731
    nome = lambda r, idx, ks, per: " · ".join([str(txt(r[idx[k]])) for k in ks] + ([per] if per else []))  # noqa: E731

    # o que cada item ligado informa: [nome da chave] + atributos próprios (valor único ou "(vários)")
    for L in Ls:
        L["_sem"] = [f"(sem {L['tipo'].lower()})"] * (1 + len(L["attrs"]))
        js, info = [L["ib"][d["key"]] for d in L["attrs"]], {}
        for r, _x, g in L["ligadas"]:
            v = info.get(g)
            if v is None:
                info[g] = [nome(r, L["ib"], L["kb"], g[1] if L["nivel"] else "")] + [txt(r[j]) for j in js]
            else:
                for n, j in enumerate(js, 1):
                    if v[n] != txt(r[j]):
                        v[n] = VAR
        L["_info"] = {}
        for g, its in L["liga"].items():
            v = info[its[0]]
            for it in its[1:]:
                v = [a if a == b else VAR for a, b in zip(v, info[it])]
            L["_info"][g] = v
        L["_vindo"] = {}  # item -> o que os lançamentos do principal ligados a ele dizem

    jp = [ia[d["key"]] for d in pa]

    def do_principal():
        """Para cada lançamento do principal: chave, atributos e, por datamart ligado, o que ele encontrou."""
        for n, r in enumerate(P["linhas"]):
            per = I._periodo(r[ia[dta]], P["tempo"]["nivel"] if P["tempo"] else "ano") if dta else ""
            yield n, r, [nome(r, ia, P["ka"], per)], [txt(r[j]) for j in jp], [L["_info"].get(L["gp"][n]) for L in Ls]

    for n, _r, ch, at, achou in do_principal():
        plano = ch + at + [x for L, v in zip(Ls, achou) for x in (["Sim" if v else "Não"] + (v or L["_sem"]))]
        for L, v in zip(Ls, achou):
            if not v:
                continue
            for it in L["liga"][L["gp"][n]]:
                ja = L["_vindo"].get(it)
                if ja is None:
                    L["_vindo"][it] = list(plano)
                elif ja != plano:
                    L["_vindo"][it] = [a if a == b else VAR for a, b in zip(ja, plano)]

    zeros = {ta: ["0"] * len(P["ma"])} | {L["tipo"]: ["0"] * len(L["mb"]) for L in Ls}

    def montar(tipo, data, ch, at, lig, valores):
        """lig: por datamart, [tem?, chave, atributos...]"""
        out = [tipo, data, ch] + [v[1] for v in lig] + [v[0] for v in lig] + at + [x for v in lig for x in v[2:]]
        for t in zeros:
            out += valores if t == tipo else zeros[t]
        return out

    def linhas():
        for _n, r, ch, at, achou in do_principal():
            yield montar(ta, txt(r[ia[dta]]) if dta else "", ch[0], at, [["Sim"] + v if v else ["Não"] + L["_sem"] for L, v in zip(Ls, achou)],
                         [I._num(r[ia[m["column"]]]) for m in P["ma"]])
        cortes, p = [], 1 + len(pa)
        for L in Ls:
            cortes.append((p, p + 2 + len(L["attrs"])))
            p = cortes[-1][1]
        for q, L in enumerate(Ls):
            ib = L["ib"]
            js = [ib[d["key"]] for d in L["attrs"]]
            propria = [ib[L["proprios"][d["key"]]] if d["key"] in L["proprios"] else None for d in pa]
            for r, _x, g in L["ligadas"]:
                v = L["_vindo"][g]
                # em comum: vale o que o principal diz; se ele diz vários, o valor do próprio lançamento
                at = [txt(r[j]) if a == VAR and j is not None else a for a, j in zip(v[1:1 + len(pa)], propria)]
                lig = [list(v[a:b]) for a, b in cortes]
                for x in lig:
                    if x[0] == VAR:  # parte dos pagamentos tem, parte não
                        x[0] = "Sim"
                lig[q] = ["Sim", nome(r, ib, L["kb"], g[1] if L["nivel"] else "")] + [txt(r[j]) for j in js]
                yield montar(L["tipo"], txt(r[ib[L["dtb"]]]) if L["dtb"] else "", v[0], at, lig, [I._num(r[ib[m["column"]]]) for m in L["mb"]])

    tipos = " + ".join([ta.lower()] + [L["tipo"].lower() for L in Ls])
    return I._finalizar(pid, spec, P, Ls, C, linhas(), "fato", rot, {
        "tempos": {"Data do lançamento": lambda nt: f"{nt} do lançamento"}, "contagens": [], "saldo": None,
        "rotulo_linhas": f"Lançamentos ({tipos})", "chaves_datamart": chaves,
        "regra": f"Entra todo {ta.lower()}. De {', '.join(L['tipo'].lower() for L in Ls)}, só o que tem {ta.lower()} pela chave; o resto fica fora e é conciliado."})


__all__ = ["construir", "avisos"]
