"""Reconstrói, no mesmo id, os cubos cuja data veio em colunas separadas (Ano, Mês, Dia).

Uso: python scripts/reconstruir_tempo_cubos.py            (reconstrói e mostra a conferência)
     python scripts/reconstruir_tempo_cubos.py --conferir (só mostra o que seria feito)
Não aprova nada: o cubo reconstruído volta para "proposta". Os totais precisam bater com os de antes;
se não baterem, o cubo anterior é restaurado.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from core.cube import builder, consultar, tempo  # noqa: E402
from core.cube.profile import ler_tabela  # noqa: E402


def brl(v) -> str:
    return f"{v or 0:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def totais(man: dict) -> dict:
    meds = [m["key"] for m in man["measures"] if m["agg"] in ("sum", "count")]
    return consultar(man["project_id"], man["id"], [], meds)["rows"][0]


def main(conferir: bool = False) -> int:
    refeitos, falhas, todos = set(), 0, builder.listar()
    for c in todos:
        pid, cid = c["project_id"], c["id"]
        man = builder.carregar(pid, cid)
        cols = [m["coluna"] for m in man["mapping"] if m.get("papel") == "tempo"]
        if not man.get("storage") or man.get("integracao") or not cols or man.get("time_parts"):
            continue
        pasta = builder.pasta(pid, cid)
        cab, linhas = ler_tabela(pasta / "source.csv")
        grupos = tempo.partes(cols, linhas, {x: i for i, x in enumerate(cab)})
        if not grupos:
            continue
        print(f"\nCubo “{man['name']}” ({cid}): " + "; ".join(" + ".join(g.values()) for g in grupos))
        if conferir:
            continue
        antes = totais(man)
        nomes = ("manifest.json", "cube.sqlite")
        for n in nomes:
            shutil.copy2(pasta / n, pasta / (n + ".antes"))
        try:
            novo = builder.construir(pid, cid)
            depois = totais(novo)
            if any(abs((antes[k] or 0) - (depois[k] or 0)) > 0.01 for k in antes):
                raise ValueError("os totais mudaram na reconstrução")
        except Exception as e:  # noqa: BLE001 - qualquer falha devolve o cubo anterior
            for n in nomes:
                shutil.copy2(pasta / (n + ".antes"), pasta / n)
            print(f"  NÃO reconstruído ({e}); o cubo anterior foi mantido.")
            falhas += 1
            continue
        refeitos.add(cid)
        rot = {m["key"]: m["label"] for m in novo["measures"]}
        print("  totais iguais aos de antes: " + " · ".join(f"{rot[k]} {brl(v)}" for k, v in depois.items()))
        for t in novo["time_parts"]:
            meds = list(depois)
            print(f"  por ano ({t['label']}):")
            for r in consultar(pid, cid, [t["key"] + "_ano"], meds, ordenar_por=t["key"] + "_ano", desc=False)["rows"]:
                print(f"    {r[t['key'] + '_ano']}: " + " · ".join(f"{rot[k]} {brl(r[k])}" for k in meds))
        for a in novo["warnings"]:
            print("  atenção: " + a)
        print("  situação: proposta — confira e clique em “Aprovar para produtos”.")
    for c in todos:
        integ = builder.carregar(c["project_id"], c["id"]).get("integracao") or {}
        partes = [integ.get("principal"), integ.get("ligado")] + list(integ.get("ligados") or [])
        if refeitos & {x.get("id") for x in partes if isinstance(x, dict)}:
            print(f"\nO cubo integrado “{c['name']}” usa um cubo reconstruído: junte-o de novo em “Juntar cubos”.")
    if not refeitos and not falhas and not conferir:
        print("\nNenhum cubo precisava de reconstrução.")
    return 1 if falhas else 0


if __name__ == "__main__":
    raise SystemExit(main("--conferir" in sys.argv[1:]))
