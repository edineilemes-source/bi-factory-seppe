"""Cruzamento só de leitura entre dois cubos. Dados sintéticos."""
from __future__ import annotations

import core.cube as cube
from scripts import comparar_cubos as cp


def _cubo(nome, csv, papeis):
    man = cube.propor_cubo("prj-comp", nome, "p.csv", csv.encode())
    mapa = []
    for m in man["mapping"]:
        papel, rot = papeis[m["coluna"]]
        mapa.append({**m, "papel": papel, "label": rot, "grupo": rot if papel == "dimensao" else m.get("grupo"),
                     "parte": "codigo" if papel == "dimensao" else m.get("parte")})
    return cube.construir("prj-comp", man["id"], mapa)["id"]


def test_mesma_linha_mesma_data_e_sobras(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("BI_FACTORY_CUBE_ROOT", str(tmp_path))
    a = _cubo("Liquidação", "Data;Liq;L;P\n08/02/2022;1;3000;96\n09/02/2022;2;100;0\n",
              {"Data": ("tempo", "Data"), "Liq": ("dimensao", "Liquidação"), "L": ("medida", "Valor liquidado"), "P": ("medida", "Valor pago")})
    b = _cubo("Pago", "Ano;Mês;Dia;Nº;Liquidado;Total\n2022;fev;8;1;3000;96\n2022;mar;9;2;100;0\n2023;jan;1;3;50;50\n",
              {"Ano": ("tempo", "Ano"), "Mês": ("tempo", "Mês"), "Dia": ("tempo", "Dia"), "Nº": ("dimensao", "Liquidação"),
               "Liquidado": ("medida", "Valor liquidado"), "Total": ("medida", "Valor pago")})
    assert cp.main(a, b) == 0
    t = capsys.readouterr().out
    assert "mesma linha e mesma data: 1 · mesma linha com outra data: 1" in t
    assert "só em Pago: 1 linhas (Valor liquidado 50,00 · Valor pago 50,00)" in t and "2023 1" in t
    assert "até 5%: 1 linhas" in t and "100%: 1 linhas" in t
