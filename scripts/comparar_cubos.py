"""Cruza dois cubos do mesmo projeto linha a linha, sem alterar nada. Só imprime contagens e totais.

Uso: .venv/bin/python scripts/comparar_cubos.py cub-A cub-B
Campos em comum são os de mesma dimensão (códigos) e as medidas de mesmo nome.
"""
from __future__ import annotations

import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.cube import builder, packs, tempo  # noqa: E402
from core.cube.profile import ler_tabela, numero  # noqa: E402

FAIXAS = [(0.0, "zero"), (0.05, "até 5%"), (0.10, "5 a 10%"), (0.20, "10 a 20%"), (0.35, "20 a 35%"), (0.60, "35 a 60%"),
          (0.9999, "60 a 99%"), (1.0001, "100%"), (float("inf"), "mais de 100%")]


def br(v, casas=2) -> str:
    return f"{v or 0:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def codigo(v: str) -> str:
    v = v.strip()
    return re.sub(r"^0+(?=\d)", "", re.sub(r"\.0+$", "", v))


def carregar(cid: str) -> dict:
    achado = next((c for c in builder.listar() if c["id"] == cid), None)
    if not achado:
        raise SystemExit(f"Cubo {cid} não encontrado em {builder.raiz()}")
    man = builder.carregar(achado["project_id"], cid)
    cab, linhas = ler_tabela(builder.pasta(achado["project_id"], cid) / "source.csv")
    idx = {c: i for i, c in enumerate(cab)}
    m = man["mapping"]
    dims = {packs.norm(x["grupo"]): idx[x["coluna"]] for x in m if x.get("papel") == "dimensao" and x.get("grupo") and x.get("parte") == "codigo"}
    meds = {packs.norm(x["label"]): (x["label"], idx[x["coluna"]]) for x in m if x.get("papel") == "medida"}
    cols = [x["coluna"] for x in m if x.get("papel") == "tempo"]
    g = tempo.partes(cols, linhas, idx)
    if g and not g[0]["data"]:
        data = tempo.montar(g[0]["parts"], idx)
    else:
        j = idx[cols[0]] if cols else None
        data = (lambda r: tempo.data_ou_periodo(r[j])) if cols else (lambda r: "")
    return {"nome": man["name"], "linhas": linhas, "dims": dims, "meds": meds, "data": data}


def proporcao(c: dict, a: str, b: str) -> None:
    """Quanto a medida b representa de a, linha a linha."""
    n, v = Counter(), defaultdict(float)
    for r in c["linhas"]:
        x, y = numero(r[c["meds"][a][1]]) or 0.0, numero(r[c["meds"][b][1]]) or 0.0
        if not x:
            continue
        p = y / x
        f = "sinal contrário" if p < 0 else next(nome for lim, nome in FAIXAS if p <= lim)
        n[f] += 1
        v[f] += x
    print(f"\n[{c['nome']}] {c['meds'][b][0]} como parte de {c['meds'][a][0]}:")
    for f in [nome for _l, nome in FAIXAS] + ["sinal contrário"]:
        if n[f]:
            print(f"  {f}: {n[f]} linhas · {c['meds'][a][0]} {br(v[f])}")


def main(ida: str, idb: str) -> int:
    A, B = carregar(ida), carregar(idb)
    dims = sorted(set(A["dims"]) & set(B["dims"]))
    meds = sorted(set(A["meds"]) & set(B["meds"]))
    print(f"[{A['nome']}] {len(A['linhas'])} linhas × [{B['nome']}] {len(B['linhas'])} linhas")
    print("códigos em comum: " + (", ".join(dims) or "nenhum") + " · medidas em comum: " + (", ".join(meds) or "nenhuma"))
    if not dims or not meds:
        print("Sem campos em comum para cruzar.")
        return 1
    for ms in ([meds[0]], meds):
        def chave(c, r):
            return tuple(codigo(r[c["dims"][d]]) for d in dims) + tuple(round(numero(r[c["meds"][m][1]]) or 0.0, 2) for m in ms)
        datas = defaultdict(Counter)
        for r in A["linhas"]:
            datas[chave(A, r)][A["data"](r)] += 1
        mesma = outra = 0
        sobra, anos = [], Counter()
        pend = []
        for r in B["linhas"]:  # primeiro quem bate também na data; depois quem só difere na data
            k, d = chave(B, r), B["data"](r)
            if datas[k][d] > 0:
                datas[k][d] -= 1
                mesma += 1
            else:
                pend.append((r, k))
        for r, k in pend:
            d = next((x for x, n in datas[k].items() if n > 0), None)
            if d is None:
                sobra.append(r)
            else:
                datas[k][d] -= 1
                outra += 1
        falta = sum(n for c in datas.values() for n in c.values() if n > 0)
        for r in sobra:
            anos[B["data"](r)[:4] or "sem data"] += 1
        print(f"\nCruzando pelos códigos e por {', '.join(A['meds'][m][0] for m in ms)}:")
        print(f"  mesma linha e mesma data: {mesma} · mesma linha com outra data: {outra}")
        print(f"  só em {A['nome']}: {falta} linhas · só em {B['nome']}: {len(sobra)} linhas ("
              + " · ".join(f"{B['meds'][m][0]} {br(sum(numero(r[B['meds'][m][1]]) or 0.0 for r in sobra))}" for m in meds) + ")")
        print("  só em " + B["nome"] + ", por ano: " + (" · ".join(f"{a} {n}" for a, n in sorted(anos.items())) or "nenhuma"))
    for c in (A, B):
        nomes = list(c["meds"])
        pago = next((m for m in nomes if "pago" in m), None)
        liq = next((m for m in nomes if "liquid" in m and "saldo" not in m), None)
        if pago and liq:
            proporcao(c, liq, pago)
    return 0


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    raise SystemExit(main(sys.argv[1], sys.argv[2]))
