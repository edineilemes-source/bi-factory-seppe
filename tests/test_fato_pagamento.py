"""Fato pagamento: uma linha por pagamento; empenho e liquidação são buscados pela chave do pagamento.
Unidades gestoras escritas de formas diferentes, pagamento sem UG e sem liquidação."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_fato_geral as g  # noqa: E402
from test_fato_geral import PID, _soma, dw  # noqa: F401
from core.cube import casar

PAG = """Ano;Mes;UG;Num;Liq;Pago
2025;fev;SESAU;1;11;400
2025;mar;Sec. Mun. de Saúde - SESAU;1;12;200
2025;abr;SESAU;1;;50
2025;mar;Secretaria Municipal de Educação;1;21;300
2025;jan;;7;41;70
2025;mai;;1;;5
2025;mai;Secretaria Extinta;2;;8
"""


@pytest.fixture()
def pagamento(monkeypatch, request):
    monkeypatch.setattr(g, "PAG", PAG)
    monkeypatch.setattr(g, "EMP", g.EMP.replace("Saúde - SESAU", "Secretaria Municipal de Saúde - SESAU").replace("Educação - SEMED", "SECRETARIA MUNICIPAL DE EDUCACAO - SEMED"))
    return request.getfixturevalue("dw")


def _spec(integ, e, li, p, **kw):
    return g._spec(integ, e, li, p, grao="fato_principal", **kw)


def test_casa_nomes():
    r = casar.casar(["SEMADI", "Sec. Mun. de Saúde", "Instituto Municipal de Previdencia de Campo Grande - IMPCG", "Agência X - AGX", "Secretaria Municipal de Infraestrutura e Serviços Públicos -"],
                    ["Secretaria Municipal de Administração e Inovação - SEMADI", "SECRETARIA MUNICIPAL DE SAÚDE - SESAU", "IMPCG", "Secretaria Municipal de Infraestrutura e Servicos Publicos - SISEP"])
    assert r["a"] == {"SEMADI": "Secretaria Municipal de Administração e Inovação - SEMADI", "Sec. Mun. de Saúde": "SECRETARIA MUNICIPAL DE SAÚDE - SESAU",
                      "Instituto Municipal de Previdencia de Campo Grande - IMPCG": "IMPCG", "Agência X - AGX": None,
                      "Secretaria Municipal de Infraestrutura e Serviços Públicos -": "Secretaria Municipal de Infraestrutura e Servicos Publicos - SISEP"}
    # unidades diferentes com nomes próximos não se misturam
    r = casar.casar(["Fundo Municipal de Saúde", "Fundo Municipal de Assistência Social"], ["Fundo Municipal de Esporte - FAE", "Secretaria Municipal de Saúde - SESAU"])
    assert r["sem"] == ["Fundo Municipal de Saúde", "Fundo Municipal de Assistência Social"]
    assert casar.casar(["X Y"], ["Z W"], {"X Y": "Z W"})["pares"][0]["como"] == "escolhido por você"
    assert not casar.sao_nomes(["0524S", "0505F"]) and not casar.sao_nomes(["123", "456"])


def test_uma_linha_por_pagamento_com_o_que_vem_dos_outros(pagamento):
    mod, integ, e, li, p = pagamento
    spec = _spec(integ, e, li, p)
    assert spec["ligados"][0]["chave"] == {"num": "num", "ug": "ug"}  # a UG entra na chave mesmo escrita de outra forma
    man = integ.construir_integrado(PID, spec)
    assert man["source"]["rows"] == 7 and all(c["ok"] for c in man["integracao"]["conciliacao"]), man["integracao"]["conciliacao"]
    conc = {c["medida"]: (c["no_cubo"], c["fora"]) for c in man["integracao"]["conciliacao"]}
    # empenho 2 (Saúde): pago por uma secretaria sem par, mas o número só existe numa unidade
    assert conc == {"Valor pago": (1033, 0), "Valor empenhado": (1770, 0), "Valor liquidado": (970, 500)}
    # o empenho 1 da Saúde tem 3 pagamentos e o valor dele conta uma vez, no total e em cada mês
    q = _soma(mod, man, ["Contrato (empenho)"])
    assert q[("C1",)] == (650, 900, 600) and q[("C2",)] == (300, 300, 300)
    mes = _soma(mod, man, ["Mês do pagamento" if any(d["label"] == "Mês do pagamento" for d in man["dimensions"]) else next(d["label"] for d in man["dimensions"] if d["key"].endswith("_mes"))])
    assert mes[("2025-02",)] == (400, 900, 400) and mes[("2025-03",)] == (500, 1200, 500) and mes[("2025-04",)] == (50, 900, 0)
    assert _soma(mod, man, ["Tem liquidação?"])[("Não",)][0] == 63
    # pagamento sem UG: o 7 só existe na Saúde (liga e a UG é preenchida); o 1 existe em duas (não adivinha)
    ug = _soma(mod, man, ["Unidade gestora", "Tem empenho?"])
    assert ug[("Secretaria Municipal de Saúde - SESAU", "Sim")][0] == 70
    assert ug[("", "Não")][0] == 5 if ("", "Não") in ug else ug[("(não informado)", "Não")][0] == 5
    f = man["integracao"]["desenho"]["fato"]
    assert ["Unidade gestora", "opcional"] in f["chaves"] and ["Liquidação", "opcional"] in f["chaves"] and ["Empenho", "sempre"] in f["chaves"]
    assert f["trazidos"] == [["Contrato", "Empenho"], ["Credor", "Liquidação"]]
    # pergunta do gráfico e linhas do editor
    emp = next(m for m in man["measures"] if m["label"] == "Valor empenhado")
    assert emp["agg"] == "sum_distinct"
    mod.aprovar(PID, man["id"], "eu")
    ct = next(d["key"] for d in man["dimensions"] if d["label"] == "Contrato (empenho)")
    r = mod.perguntar(PID, man["id"], {"measures": [{"calc": "measure", "key": emp["key"]}], "groupBy": [ct], "limit": {"n": 1, "others": True}})
    assert [x["m0"] for x in r["rows"]] == [900, 870]
    assert emp["key"] not in mod.linhas_editor(PID, man["id"])["measures"]


def test_nomes_sem_par_e_escolha_do_usuario(pagamento):
    mod, integ, e, li, p = pagamento
    spec = _spec(integ, e, li, p)
    d = integ.diagnosticar(PID, spec)
    n = d["ligados"][0]["nomes"][0]
    assert (n["campo"], n["sem"]) == ("ug", [{"nome": "Secretaria Extinta", "linhas": 1}])
    assert any("não têm par" in a for a in d["avisos"]) and any("não trazem a chave da liquidação" in a for a in d["avisos"]), d["avisos"]
    spec["ligados"][0]["depara"] = {"ug": {"Secretaria Extinta": n["opcoes"][0]}}
    assert integ.diagnosticar(PID, spec)["ligados"][0]["nomes"][0]["sem"] == []


def test_refaz_o_mesmo_cubo(pagamento):
    mod, integ, e, li, p = pagamento
    man = integ.construir_integrado(PID, _spec(integ, e, li, p))
    novo = integ.refazer(PID, man["id"])
    assert novo["id"] == man["id"] and [m["agg"] for m in novo["measures"]] == [m["agg"] for m in man["measures"]]


def test_empenho_principal_soma_as_liquidacoes(pagamento):
    mod, integ, e, li, p = pagamento
    s = integ.sugerir(PID, e, ligados=[p])
    man = integ.construir_integrado(PID, {"principal": e, "tipo_a": "Empenho", "chave": s["chave_fato"], "grao": "fato_principal",
                                          "ligados": [{"cubo": p, "tipo": "Pago", "chave": s["ligados"][0]["mapa"]}]})
    assert all(c["ok"] for c in man["integracao"]["conciliacao"]), man["integracao"]["conciliacao"]
    assert _soma(mod, man, ["Contrato"])[("C1",)] == (900, 650)
