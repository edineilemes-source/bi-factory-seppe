"""Conferência só de leitura dos cubos. Dados sintéticos."""
from __future__ import annotations

import core.cube as cube
from core.cube import builder
from scripts import conferir_cubos as cf


def test_confere_sem_alterar_e_aponta_valor_repetido(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("BI_FACTORY_CUBE_ROOT", str(tmp_path))
    csv = "Data;Liq;Liquidado;Pago\n08/02/2022;1;3000;96\n09/02/2022;1;3000;1.234\n10/02/2023;2;50;50\n"
    man = cube.propor_cubo("prj-conf", "Pagamento", "p.csv", csv.encode())
    papel = {"Data": "tempo", "Liq": "dimensao", "Liquidado": "medida", "Pago": "medida"}
    man = cube.construir("prj-conf", man["id"], [{**m, "papel": papel[m["coluna"]]} for m in man["mapping"]])
    d = builder.pasta("prj-conf", man["id"])
    antes = {p.name: p.read_bytes() for p in d.iterdir()}
    assert cf.main() == 0
    t = capsys.readouterr().out
    assert "Tempo único" in t and "2023:" in t
    assert "1 linhas · total contando uma vez só: 3.050,00" in t
    assert "1 no formato 1.234" in t and "1 iguais · 2 menores" in t
    assert {p.name: p.read_bytes() for p in d.iterdir()} == antes
