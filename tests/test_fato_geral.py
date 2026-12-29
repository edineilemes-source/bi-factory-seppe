"""Fato geral: Pago (principal) + Empenho + Liquidação, cada um com a sua chave. Só entra o que tem pagamento."""
from __future__ import annotations

import importlib

import pytest

PID = "prj-fato-geral"
EMP = """Data;Cod;UG;Num;Contrato;Valor
10/01/2025;01;Saúde - SESAU;1;C1;1000
12/01/2025;02;Educação - SEMED;1;C2;300
15/01/2025;01;Saúde - SESAU;2;C3;500
20/12/2024;01;Saúde - SESAU;7;C7;70
10/02/2025;01;Saúde - SESAU;1;C1;-100
"""
LIQ = """Data;Num;Liq;Credor;Valor
05/02/2025;1;11;F1;400
05/03/2025;1;12;F1;200
06/03/2025;1;21;F2;300
07/03/2025;2;31;F3;500
02/01/2025;7;41;F7;70
"""
# o empenho 2 não foi pago; o 1 da Saúde tem três pagamentos (um sem liquidação); o 7 é restos a pagar de 2024
PAG = """Ano;Mes;UG;Num;Liq;Pago
2025;fev;SAUDE - SESAU;1;11;400
2025;mar;SAUDE - SESAU;1;12;200
2025;abr;SAUDE - SESAU;1;;50
2025;mar;EDUCACAO - SEMED;1;21;300
2025;jan;SAUDE - SESAU;7;41;70
2025;mai;SAUDE - SESAU;99;;5
"""
T = lambda c, k, l: {"coluna": c, "key": k, "label": l, "papel": "tempo", "editor": True}  # noqa: E731,E741
D = lambda c, k, l, g=None, p=None: {"coluna": c, "key": k, "label": l, "papel": "dimensao", "editor": True, "grupo": g, "parte": p}  # noqa: E731,E741
M = lambda c, k, l: {"coluna": c, "key": k, "label": l, "papel": "medida"}  # noqa: E731,E741


@pytest.fixture()
def dw(tmp_path, monkeypatch):
    monkeypatch.setenv("BI_FACTORY_CUBE_ROOT", str(tmp_path))
    import core.cube as mod
    mod = importlib.reload(mod)
    from core.cube import fato_geral, integrar
    integrar = importlib.reload(integrar)
    importlib.reload(fato_geral)

    def cubo(nome, csv, mapa):
        return mod.construir(PID, mod.propor_cubo(PID, nome, "x.csv", csv.encode())["id"], mapa)["id"]
    e = cubo("Empenho", EMP, [T("Data", "data_e", "Data do empenho"), D("Cod", "ugc", "Unidade gestora (código)", "Unidade gestora", "codigo"),
                              D("UG", "ug", "Unidade gestora", "Unidade gestora", "descricao"), D("Num", "num", "Empenho"), D("Contrato", "ct", "Contrato"), M("Valor", "v", "Valor empenhado")])
    li = cubo("Liquidação", LIQ, [T("Data", "data_l", "Data da liquidação"), D("Num", "num", "Empenho"), D("Liq", "liq", "Liquidação"), D("Credor", "cr", "Credor"), M("Valor", "v", "Valor liquidado")])
    p = cubo("Pago", PAG, [T("Ano", "ano", "Ano"), T("Mes", "mes", "Mês"), D("UG", "ug", "Unidade gestora", "Unidade gestora", "descricao"), D("Num", "num", "Empenho"), D("Liq", "liq", "Liquidação"), M("Pago", "v", "Valor pago")])
    return mod, integrar, e, li, p


def _spec(integ, e, li, p, **kw):
    s = integ.sugerir(PID, p, ligados=[e, li])
    ligs = [{"cubo": c, "tipo": t, "chave": {k: b for k, b in x["mapa"].items() if x["coincide"][k] >= 50}} for c, t, x in zip((e, li), ("Empenho", "Liquidação"), s["ligados"])]
    return {"principal": p, "tipo_a": "Pago", "chave": s["chave_fato"], "grao": "fato", "ligados": ligs, "name": "DW", **kw}


def _soma(mod, man, dims, filtro=None):
    ms = [m["key"] for m in man["measures"] if m["agg"] in ("sum", "sum_distinct")]
    key = {d["label"]: d["key"] for d in man["dimensions"]}
    rs = mod.consultar(PID, man["id"], [key[d] for d in dims], ms, filtro and {key[k]: v for k, v in filtro.items()})["rows"]
    return {tuple(str(r[key[d]]) for d in dims): tuple(r[m] for m in ms) for r in rs}


def test_cada_datamart_com_a_sua_chave_e_so_o_que_tem_pagamento(dw):
    mod, integ, e, li, p = dw
    spec = _spec(integ, e, li, p)
    assert spec["ligados"][0]["chave"] == {"num": "num", "ug": "ug"}       # empenho: número + UG (nome com nome, sem acento)
    assert spec["ligados"][1]["chave"] == {"num": "num", "liq": "liq"}     # liquidação: não tem UG; usa o número dela
    man = integ.construir_integrado(PID, spec)
    i = man["integracao"]
    assert all(c["ok"] for c in i["conciliacao"])
    conc = {c["medida"]: (c["origem"], c["no_cubo"], c["fora"]) for c in i["conciliacao"]}
    assert conc == {"Valor pago": (1025, 1025, 0), "Valor empenhado": (1770, 1270, 500), "Valor liquidado": (1470, 970, 500)}
    # lado a lado pela chave do empenho: não repete o empenhado a cada pagamento nem mistura as duas UGs
    q = _soma(mod, man, ["Chave: Empenho"])
    assert q[("1 · Saúde - SESAU · 2025",)] == (650, 900, 600)
    assert q[("1 · Educação - SEMED · 2025",)] == (300, 300, 300)
    assert q[("7 · Saúde - SESAU · 2024",)] == (70, 70, 70)                 # restos a pagar: empenho do ano anterior
    assert q[("(sem empenho)",)] == (5, 0, 0)
    # liquidação não é obrigatória
    assert _soma(mod, man, ["Tipo de lançamento", "Tem liquidação?"])[("Pago", "Não")] == (55, 0, 0)
    # dimensões de um datamart valem para os outros: contrato (do empenho) filtra pago e liquidado
    assert _soma(mod, man, ["Contrato (empenho)"])[("C1",)] == (650, 900, 600)
    # em comum: a UG do pagamento chega ao empenhado e ao liquidado (que nem tem UG)
    assert _soma(mod, man, ["Unidade gestora"])[("EDUCACAO - SEMED",)] == (300, 300, 300)
    # cada valor no seu mês
    mes = _soma(mod, man, ["Mês do lançamento"])
    assert mes[("2025-01",)] == (70, 1300, 70) and mes[("2024-12",)] == (0, 70, 0)
    assert i["chaves_datamart"] == ["Chave: Pago", "Chave: Empenho", "Chave: Liquidação"]
    assert i["origem_campos"]["Unidade gestora"] == "Pago + Empenho"
    assert man["source"]["rows"] == 6 + 4 + 4


def test_os_datamarts_nao_mudam_e_o_diagnostico_explica(dw):
    mod, integ, e, li, p = dw
    antes = {c: (mod.carregar(PID, c), (mod.builder.pasta(PID, c) / "source.csv").read_bytes()) for c in (e, li, p)}
    spec = _spec(integ, e, li, p)
    d = integ.diagnosticar(PID, spec)
    integ.construir_integrado(PID, spec)
    assert antes == {c: (mod.carregar(PID, c), (mod.builder.pasta(PID, c) / "source.csv").read_bytes()) for c in (e, li, p)}
    assert [(x["ligadas"], x["fora"], x["p_com"]) for x in d["ligados"]] == [(4, 1, 5), (4, 1, 4)]
    assert not any("só " in a for a in d["avisos"])  # ficar de fora sem pagamento é a regra, não um problema
    assert any("Pago sem empenho: 1 de 6" in a and "R$ 5,00" in a for a in d["avisos"]), d["avisos"]
    # sem a UG na chave do empenho, avisa que mistura
    spec["ligados"][0]["chave"] = {"num": "num"}
    assert any(a.startswith("Empenho: a chave") and "Unidade gestora" in a for a in integ.diagnosticar(PID, spec)["avisos"])
    # juntar pelo mês tira empenho pago em outro mês, e a tela diz quanto
    spec = _spec(integ, e, li, p, tempo={"dim": integ._datas(mod.carregar(PID, p))[0]["key"], "nivel": "mes"})
    assert any("em outro mês" in a for a in integ.diagnosticar(PID, spec)["avisos"])


def test_empenho_como_principal_liga_o_que_vem_depois(dw):
    mod, integ, e, li, p = dw
    s = integ.sugerir(PID, e, ligados=[p])
    man = integ.construir_integrado(PID, {"principal": e, "tipo_a": "Empenho", "chave": s["chave_fato"], "grao": "fato",
                                          "ligados": [{"cubo": p, "tipo": "Pago", "chave": s["ligados"][0]["mapa"]}]})
    conc = {c["medida"]: (c["no_cubo"], c["fora"]) for c in man["integracao"]["conciliacao"]}
    assert conc == {"Valor empenhado": (1770, 0), "Valor pago": (1020, 5)}  # inclui o pago em 2025 do empenho de 2024


def test_refaz_com_dados_novos(dw):
    mod, integ, e, li, p = dw
    man = integ.construir_integrado(PID, _spec(integ, e, li, p))
    mod.aprovar(PID, man["id"], "eu")
    novo = integ.refazer(PID, man["id"])
    assert (novo["id"], novo["status"], novo["source"]["rows"]) == (man["id"], "aprovado", 14)
    assert [d["key"] for d in novo["dimensions"]] == [d["key"] for d in man["dimensions"]]
