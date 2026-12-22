"""Confere os cubos guardados, sem alterar nada: situação da dimensão Tempo, totais por ano e,
quando há duas ou mais medidas, sinais de valor repetido ou mal lido. Só imprime totais e contagens.

Uso: .venv/bin/python scripts/conferir_cubos.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.cube import builder, consultar  # noqa: E402
from core.cube.profile import ler_tabela, numero  # noqa: E402

MILHAR = re.compile(r"-?[1-9]\d{0,2}\.\d{3}")  # "1.234": mil duzentos e trinta e quatro ou 1,234?


def br(v, casas=2) -> str:
    return f"{v or 0:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def situacao_tempo(man: dict) -> str:
    if not man.get("storage"):
        return "cubo ainda não construído"
    td = man.get("time_dimension")
    if td:
        return "Tempo único: " + "; ".join(f"{p['label']} (grão {', '.join(p['grao']) or 'nenhuma data reconhecida'})" for p in td["roles"])
    if man.get("integracao"):
        return "cubo integrado no formato antigo: juntar de novo"
    if any(m.get("papel") == "tempo" for m in man["mapping"]):
        return "formato antigo: falta converter"
    return "sem coluna de data no mapeamento"


def totais(man: dict) -> list[str]:
    pid, cid = man["project_id"], man["id"]
    meds = [m for m in man["measures"] if m["agg"] in ("sum", "count")]
    ks = [m["key"] for m in meds]

    def txt(r):
        return " · ".join(f"{m['label']} {br(r[m['key']], 0 if m['agg'] == 'count' else 2)}" for m in meds)
    out = ["total: " + txt(consultar(pid, cid, [], ks)["rows"][0])]
    for d in man["dimensions"]:
        if d.get("kind") == "tempo" and d["key"].endswith("_ano"):
            out.append(f"por ano ({d['label']}, coluna {d['source']}):")
            out += [f"  {r[d['key']]}: {txt(r)}" for r in consultar(pid, cid, [d["key"]], ks, ordenar_por=d["key"], desc=False)["rows"]]
    return out


def valores(man: dict) -> list[str]:
    """Como cada valor foi lido da planilha e se ele se repete em várias linhas do mesmo documento."""
    meds = [m for m in man["mapping"] if m.get("papel") == "medida"]
    if len(meds) < 2 or man.get("integracao"):
        return []
    cab, linhas = ler_tabela(builder.pasta(man["project_id"], man["id"]) / "source.csv")
    idx = {c: i for i, c in enumerate(cab)}
    chaves = [idx[m["coluna"]] for m in man["mapping"] if m.get("papel") in ("dimensao", "chave")]
    out, lidos = [], {}
    for m in meds:
        j = idx[m["coluna"]]
        brutos = [r[j].strip() for r in linhas]
        ns = [numero(v) for v in brutos]
        lidos[m["label"]] = [n or 0.0 for n in ns]
        ruins = sum(1 for v, n in zip(brutos, ns) if v and n is None)
        out.append(f"{m['label']}: {sum(1 for v in brutos if not v)} em branco · {sum(1 for n in ns if n == 0)} zeros · "
                   f"{ruins} não lidos como número · {sum(1 for v in brutos if MILHAR.fullmatch(v))} no formato 1.234 (ambíguo)")
        vistos, unico, repetidas = set(), 0.0, 0
        for r, n in zip(linhas, ns):
            if not n:
                continue
            k = (tuple(r[c] for c in chaves), n)
            if k in vistos:
                repetidas += 1
            else:
                vistos.add(k)
                unico += n
        out.append(f"  mesmo valor repetido no mesmo documento: {repetidas} linhas · total contando uma vez só: {br(unico)}")
    nomes = list(lidos)
    for a in range(len(nomes)):
        for b in range(a + 1, len(nomes)):
            c = {"iguais": 0, "menor": 0, "maior": 0, "zero": 0}
            for x, y in zip(lidos[nomes[a]], lidos[nomes[b]]):
                c["zero" if not y else "iguais" if abs(x - y) < 0.005 else "menor" if abs(y) < abs(x) else "maior"] += 1
            out.append(f"linha a linha, {nomes[b]} frente a {nomes[a]}: {c['iguais']} iguais · {c['menor']} menores · "
                       f"{c['maior']} maiores · {c['zero']} zerados")
    return out


def main() -> int:
    cubos = builder.listar()
    print(f"{len(cubos)} cubos em {builder.raiz()}")
    for c in cubos:
        man = builder.carregar(c["project_id"], c["id"])
        print(f"\n[{man['name']}] {man['id']} · {man['status']} · {c['rows']} linhas · criado {str(man.get('created_at'))[:16]}")
        print("  " + situacao_tempo(man))
        if not man.get("storage"):
            continue
        try:
            for x in totais(man) + valores(man) + ["atenção: " + a for a in man.get("warnings") or []]:
                print("  " + x)
        except Exception as e:  # noqa: BLE001 - um cubo com defeito não impede a conferência dos outros
            print(f"  não consegui conferir: {type(e).__name__}: {e}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
