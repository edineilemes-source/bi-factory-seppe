"""Planilha de conferência × cubo. Dados sintéticos no formato da extração real (duas partes: com data e com liquidação)."""
from __future__ import annotations

import importlib

import pytest

PID = "prj-comparar"
CAB = ["Data Pagamento", "Número do Empenho", "Número Liquidação", "Nº Banco Origem", "Pago"]


@pytest.fixture()
def cubo(tmp_path, monkeypatch):
    monkeypatch.setenv("BI_FACTORY_CUBE_ROOT", str(tmp_path))
    import core.cube as mod
    mod = importlib.reload(mod)
    csv = "Ano;Mes;Num;Liq;Pago\n2025;jan;1;;100,10\n2025;fev;1;;50,00\n2025;fev;2;9;30,00\n2025;mar;3;;7,00\n2024;jan;1;;999\n"
    m = mod.propor_cubo(PID, "Pago", "p.csv", csv.encode())
    t = lambda c, k, l, p: {"coluna": c, "key": k, "label": l, "papel": p, "editor": True}  # noqa: E731,E741
    return mod.construir(PID, m["id"], [t("Ano", "ano", "Ano", "tempo"), t("Mes", "mes", "Mês", "tempo"), t("Num", "num", "Número do empenho", "dimensao"),
                                        t("Liq", "liq", "Número da liquidação", "dimensao"), t("Pago", "pago", "Valor pago", "medida")])["id"]


def test_mostra_onde_esta_a_diferenca(cubo):
    from core.cube.comparar import comparar
    linhas = [["Totais", "", "", "", "190.09999999"], ["2025-01-10", "1.0", "", "1", "100.1"], ["2025-02-03", "1", "", "1", "50"],
              ["", "2", "9", "", "30.000000004"], ["2025-02-04", "4", "", "1", "12"]]
    r = comparar(PID, cubo, "x.xlsx", CAB, linhas)
    assert r["papeis"] == {"Data Pagamento": "", "Número do Empenho": "num", "Número Liquidação": "liq", "Nº Banco Origem": "", "Pago": "pago"}
    assert (r["ano"], r["linhas"]) == ("2025", 4)
    m = r["medidas"][0]
    assert (m["total"]["arquivo"], m["total"]["cubo"], m["total"]["dif"]) == (192.1, 187.1, -5.0)
    assert round(m["declarado"], 2) == 190.1  # a linha "Totais" não entra na soma e é comparada à parte
    comp = {x["nome"]: x["dif"] for x in m["composicao"]}
    assert comp["Com Número da liquidação"] == 0 and comp["Sem Número da liquidação"] == -5
    assert {x["nome"]: x["dif"] for x in m["meses"]} == {"2025-01": 0, "2025-02": -12, "2025-03": 7} and m["meses_de"]
    n = m["niveis"][0]
    assert (n["iguais"], n["diferentes"], n["so_planilha"], n["so_cubo"]) == (2, 0, 1, 1)
    assert [(x["nome"], x["dif"], x["onde"]) for x in n["lista"]] == [("4", -12, "só na planilha"), ("3", 7, "só no cubo")]
    # sem filtro de ano entra 2024
    assert comparar(PID, cubo, "x", CAB, linhas, {"ano": ""})["medidas"][0]["total"]["cubo"] == 1186.1


def test_sem_coluna_de_valor_pede_ajuda(cubo):
    from core.cube.comparar import comparar
    r = comparar(PID, cubo, "x", ["Empenho", "Qtd"], [["1", "5"]])
    assert r["medidas"] == [] and "Nenhuma coluna de valor" in r["aviso"]
    assert comparar(PID, cubo, "x", ["Empenho", "Qtd"], [["1", "5"]], {"ano": "2025", "colunas": {"Empenho": "num", "Qtd": "pago"}})["medidas"][0]["total"]["arquivo"] == 5
