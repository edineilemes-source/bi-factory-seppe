"""Cubo integrado (Empenho + Liquidação): uma linha por lançamento de origem, dimensões herdadas do
empenho, liquidação sem empenho fora e conciliada, totais iguais aos de origem. Dados sintéticos."""
from __future__ import annotations

import importlib

import pytest

PID = "prj-integrar-teste"
EMP = "Data;Cod UG;Nome UG;Contrato;Numero;Valor\n" + "\n".join([
    "10/01/2024;01;Saúde;C1;1;1000,00",
    "15/01/2024;01;Saúde;C1;1;200,00",      # reforço do empenho 1/2024
    "12/02/2024;01;Saúde;C2;2;500,00",
    "12/02/2024;02;Educação;C3;1;300,00",   # mesmo número, outra UG
    "10/01/2025;01;Saúde;C9;1;700,00",      # número 1 de novo em 2025 (numeração recomeça)
    "11/03/2025;02;Educação;C4;2;-50,00",   # anulação
]) + "\n"
LIQ = "Data Liquidacao;Cod UG;Numero Empenho;Credor;Liquidado\n" + "\n".join([
    "20/01/2024;01;1;Fornecedor A;400,00",   # empenho 1/2024 (UG 01)
    "20/02/2024;01;1;Fornecedor A;300,00",   # empenho 1/2024 de novo (várias liquidações)
    "05/01/2025;01;2;Fornecedor B;500,00",   # empenho 2/2024 liquidado em 2025 (restos a pagar)
    "20/01/2025;01;1;Fornecedor C;650,00",   # número 1 da UG 01: ano mais recente ≤ 2025 → empenho 1/2025
    "20/02/2024;02;1;Fornecedor D;100,00",   # empenho 1/2024 da UG 02
    "20/02/2025;01;99;Fornecedor X;80,00",   # sem empenho: fica fora
]) + "\n"


@pytest.fixture()
def cubos(tmp_path, monkeypatch):
    monkeypatch.setenv("BI_FACTORY_CUBE_ROOT", str(tmp_path))
    import core.cube as mod
    mod = importlib.reload(mod)
    from core.cube import integrar
    integrar = importlib.reload(integrar)
    e = mod.propor_cubo(PID, "Empenho", "emp.csv", EMP.encode())
    e = mod.construir(PID, e["id"], [
        {"coluna": "Data", "key": "data_do_empenho", "label": "Data do empenho", "papel": "tempo", "editor": True},
        {"coluna": "Cod UG", "key": "ug_codigo", "label": "Unidade gestora (código)", "papel": "dimensao", "editor": True, "grupo": "Unidade gestora", "parte": "codigo"},
        {"coluna": "Nome UG", "key": "ug", "label": "Unidade gestora", "papel": "dimensao", "editor": True, "grupo": "Unidade gestora", "parte": "descricao"},
        {"coluna": "Contrato", "key": "contrato", "label": "Contrato", "papel": "dimensao", "editor": True},
        {"coluna": "Numero", "key": "empenho", "label": "Empenho", "papel": "dimensao", "editor": True},
        {"coluna": "Valor", "key": "valor_empenhado", "label": "Valor empenhado", "papel": "medida"}])
    l = mod.propor_cubo(PID, "Liquidação", "liq.csv", LIQ.encode())
    l = mod.construir(PID, l["id"], [
        {"coluna": "Data Liquidacao", "key": "data_liq", "label": "Data da liquidação", "papel": "tempo", "editor": True},
        {"coluna": "Cod UG", "key": "ug_codigo", "label": "Unidade gestora (código)", "papel": "dimensao", "editor": True},
        {"coluna": "Numero Empenho", "key": "empenho", "label": "Empenho", "papel": "dimensao", "editor": True},
        {"coluna": "Credor", "key": "credor", "label": "Credor", "papel": "dimensao", "editor": True},
        {"coluna": "Liquidado", "key": "liquidado", "label": "Valor liquidado", "papel": "medida"}])
    return mod, integrar, e["id"], l["id"]


def _spec(e, l, **kw):
    return {"principal": e, "ligado": l, "chave": [{"a": "empenho", "b": "empenho"}, {"a": "ug_codigo", "b": "ug_codigo"}],
            "tipo_a": "Empenho", "tipo_b": "Liquidação", "name": "Empenhado × Liquidado", **kw}


def test_sugere_a_chave_pelo_nome(cubos):
    mod, integ, e, l = cubos
    s = integ.sugerir(PID, e, l)
    assert [(p["a"], p["b"]) for p in s["chave"]] == [("empenho", "empenho"), ("ug_codigo", "ug_codigo")]


def test_diagnostico_e_conciliacao(cubos):
    mod, integ, e, l = cubos
    d = integ.diagnosticar(PID, _spec(e, l))
    assert d["principal"]["totais"] == {"valor_empenhado": 2650.0}
    assert d["ligado"]["rows"] == 6 and d["ligado"]["ligadas"] == 5 and d["ligado"]["fora"] == 1
    assert d["ligado"]["totais_fora"] == {"liquidado": 80.0}
    assert d["ligado"]["por_aproximacao"] == 3      # número 1 da UG 01 existe em 2024 e 2025
    assert d["principal"]["empenhos"] == 5 and d["principal"]["empenhos_sem_ligacao"] == 1  # 2/2025 da UG 02
    assert d["ligado"]["exemplos_fora"] == [{"empenho": "99", "ug_codigo": "01"}]


def test_cubo_integrado_totais_e_dimensoes_herdadas(cubos):
    mod, integ, e, l = cubos
    man = integ.construir_integrado(PID, _spec(e, l, grao="lancamento"))
    conc = {c["medida"]: c for c in man["integracao"]["conciliacao"]}
    assert conc["Valor empenhado"]["no_cubo"] == 2650.0 and conc["Valor empenhado"]["ok"]
    assert conc["Valor liquidado"]["origem"] == 2030.0 and conc["Valor liquidado"]["no_cubo"] == 1950.0
    assert conc["Valor liquidado"]["fora"] == 80.0 and conc["Valor liquidado"]["ok"]
    assert man["source"]["rows"] == 6 + 5  # uma linha por lançamento de origem (sem junção que duplica)
    mod.aprovar(PID, man["id"], "t")
    dims = {d["label"]: d["key"] for d in man["dimensions"]}
    meds = {m["label"]: m["key"] for m in man["measures"]}
    assert "Ano do lançamento" in dims and "Ano (empenho)" in dims and "Credor" in dims
    # por ano do EMPENHO: liquidação de 2025 do empenho 2/2024 conta em 2024
    r = mod.perguntar(PID, man["id"], {"measures": [{"key": meds["Valor empenhado"]}, {"key": meds["Valor liquidado"]},
                                                   {"key": "saldo"}], "groupBy": [dims["Ano (empenho)"]]})
    tab = {x[dims["Ano (empenho)"]]: (x["m0"], x["m1"], x["m2"]) for x in r["rows"]}
    assert tab["2024"] == (2000.0, 1300.0, 700.0)
    assert tab["2025"] == (650.0, 650.0, 0.0)
    # liquidação herda a UG (nome) e o contrato do empenho
    r = mod.perguntar(PID, man["id"], {"measures": [{"key": meds["Valor liquidado"]}], "groupBy": [dims["Contrato"]],
                                       "filters": {dims["Tipo de lançamento"]: ["Liquidação"]}})
    assert {x[dims["Contrato"]]: x["m0"] for x in r["rows"]} == {"C1": 700.0, "C2": 500.0, "C3": 100.0, "C9": 650.0}
    # credor só existe na liquidação; no empenho aparece "(não se aplica)"
    r = mod.perguntar(PID, man["id"], {"measures": [{"key": meds["Valor empenhado"]}], "groupBy": [dims["Credor"]]})
    assert {x[dims["Credor"]] for x in r["rows"] if x["m0"]} == {"(não se aplica)"}
    assert man["integracao"]["ligacao"][0]["fora"] == 1


def test_validacoes(cubos):
    mod, integ, e, l = cubos
    with pytest.raises(ValueError):
        integ.diagnosticar(PID, {"principal": e, "ligado": e, "chave": [{"a": "empenho", "b": "empenho"}]})
    with pytest.raises(ValueError):
        integ.diagnosticar(PID, {"principal": e, "ligado": l, "chave": []})
    with pytest.raises(ValueError):
        integ.diagnosticar(PID, {"principal": e, "ligado": l, "chave": [{"a": "nao_existe", "b": "empenho"}]})


def test_avisa_chave_fraca_e_ligacao_baixa(cubos):
    mod, integ, e, l = cubos
    d = integ.diagnosticar(PID, _spec(e, l))
    assert not any("fraca" in a for a in d["avisos"])
    d = integ.diagnosticar(PID, {"principal": e, "ligado": l, "chave": [{"a": "contrato", "b": "credor"}]})
    assert any("encontram correspondente" in a for a in d["avisos"])


def test_fato_por_chave_empenhado_e_liquidado_da_mesma_chave(cubos):
    """Uma linha por empenho: o total empenhado da chave e o total liquidado da MESMA chave."""
    mod, integ, e, l = cubos
    man = integ.construir_integrado(PID, _spec(e, l))  # grão padrão = chave
    assert man["integracao"]["grao"] == "chave"
    assert man["source"]["rows"] == 5  # 5 empenhos (chave + ano); liquidações somadas em cada um
    conc = {c["medida"]: c for c in man["integracao"]["conciliacao"]}
    assert conc["Valor empenhado"]["no_cubo"] == 2650.0 and conc["Valor empenhado"]["ok"]
    assert conc["Valor liquidado"]["no_cubo"] == 1950.0 and conc["Valor liquidado"]["fora"] == 80.0 and conc["Valor liquidado"]["ok"]
    # só as chaves que existem nos dois: 4 empenhos com liquidação, empenhado 2.700 × liquidado 1.950
    assert man["integracao"]["em_comum"] == {"chaves": 4, "totais": {"Valor empenhado": 2700.0, "Valor liquidado": 1950.0}}
    assert man["integracao"]["situacoes"] == {"Liquidado parcialmente": 3, "Liquidado total": 1, "Não liquidado": 1}
    mod.aprovar(PID, man["id"], "t")
    dims = {d["label"]: d["key"] for d in man["dimensions"]}
    meds = {m["label"]: m["key"] for m in man["measures"]}
    assert {"Situação (liquidação)", "Ano (empenho)", "Credor", "Ano da última data (liquidação)"} <= set(dims), dims
    assert {"Nº de empenhos", "Nº de liquidações", "Saldo (Valor empenhado − Valor liquidado)"} <= set(meds), meds
    q = lambda **p: mod.perguntar(PID, man["id"], p)
    # cada empenho com o seu empenhado e o seu liquidado
    r = q(measures=[{"key": meds["Valor empenhado"]}, {"key": meds["Valor liquidado"]}, {"key": meds["Nº de liquidações"]}],
          groupBy=[dims["Ano (empenho)"], dims["Unidade gestora (código)"], dims["Empenho"]])
    tab = {(x[dims["Ano (empenho)"]], x[dims["Unidade gestora (código)"]], x[dims["Empenho"]]): (x["m0"], x["m1"], x["m2"]) for x in r["rows"]}
    assert tab == {("2024", "01", "1"): (1200.0, 700.0, 2), ("2024", "01", "2"): (500.0, 500.0, 1), ("2024", "02", "1"): (300.0, 100.0, 1),
                   ("2025", "01", "1"): (700.0, 650.0, 1), ("2025", "02", "2"): (-50.0, 0.0, 0)}
    # comparar só os empenhos que têm liquidação
    r = q(measures=[{"key": meds["Valor empenhado"]}, {"key": meds["Valor liquidado"]}],
          groupBy=[], filters={dims["Situação (liquidação)"]: ["Liquidado parcialmente", "Liquidado total"]})
    assert (r["rows"][0]["m0"], r["rows"][0]["m1"]) == (2700.0, 1950.0)
    # credor único por empenho; sem liquidação = "(sem liquidação)"
    r = q(measures=[{"key": meds["Valor empenhado"]}], groupBy=[dims["Credor"]])
    assert {x[dims["Credor"]] for x in r["rows"]} == {"Fornecedor A", "Fornecedor B", "Fornecedor C", "Fornecedor D", "(sem liquidação)"}


def test_sugere_ug_quando_so_um_cubo_tem_o_nome(cubos, tmp_path):
    mod, integ, e, l = cubos
    csv = "Numero Empenho;Cod UG;Liquidado\n1;01;10,00\n"
    x = mod.propor_cubo(PID, "Liq só código", "x.csv", csv.encode())
    x = mod.construir(PID, x["id"], [
        {"coluna": "Numero Empenho", "key": "empenho", "label": "Empenho", "papel": "dimensao", "editor": True},
        {"coluna": "Cod UG", "key": "ug", "label": "Unidade gestora", "papel": "dimensao", "editor": True},
        {"coluna": "Liquidado", "key": "liquidado", "label": "Valor liquidado", "papel": "medida"}])
    s = integ.sugerir(PID, e, x["id"])
    assert {(p["a"], p["b"]) for p in s["chave"]} == {("empenho", "empenho"), ("ug_codigo", "ug")}


def _pago(mod):
    """Pagamento como principal: só tem o NOME da UG (sem código) e o número do empenho."""
    csv = "Data;UG;Numero;Pago\n" + "\n".join([
        "10/03/2024;Saúde;1;600,00", "10/03/2024;Educação;1;90,00", "10/02/2025;Saúde;2;500,00", "10/02/2026;Saúde;2;1,00"]) + "\n"
    p = mod.propor_cubo(PID, "Pago", "pago.csv", csv.encode())
    return mod.construir(PID, p["id"], [
        {"coluna": "Data", "key": "data_pg", "label": "Data do pagamento", "papel": "tempo", "editor": True},
        {"coluna": "UG", "key": "ug", "label": "Unidade gestora", "papel": "dimensao", "editor": True, "grupo": "Unidade gestora", "parte": "descricao"},
        {"coluna": "Numero", "key": "empenho", "label": "Empenho", "papel": "dimensao", "editor": True},
        {"coluna": "Pago", "key": "pago", "label": "Valor pago", "papel": "medida"}])["id"]


def test_pago_principal_sugere_ug_pelo_nome_e_liga_empenho_anterior(cubos):
    mod, integ, e, _l = cubos
    p = _pago(mod)
    s = integ.sugerir(PID, p, e)
    assert s["ligados"][0]["mapa"] == {"empenho": "empenho", "ug": "ug"}  # nome com nome, não nome com código
    man = integ.construir_integrado(PID, {"principal": p, "tipo_a": "Pago", "chave": ["empenho", "ug"],
                                          "ligados": [{"cubo": e, "tipo": "Empenho", "chave": s["ligados"][0]["mapa"]}]})
    # empenho 2/2024 da Saúde foi pago em 2025 e 2026: liga ao pagamento mais próximo (2025), não ao último
    q = mod.consultar(PID, man["id"], ["data_do_pagamento_ano"], ["valor_empenhado"])
    v = {str(r["data_do_pagamento_ano"]): r["valor_empenhado"] for r in q["rows"]}
    assert v["2025"] == 500 and v["2026"] == 0
    i = man["integracao"]
    assert i["avisos"] == [] and all(c["ok"] for c in i["conciliacao"])
    assert i["origem_campos"]["Valor pago"] == "Pago" and i["origem_campos"]["Valor empenhado"] == "Empenho"
    assert i["desenho"]["ligados"][0]["chaves"] == [["Empenho", "Empenho"], ["Unidade gestora", "Unidade gestora"]]


def test_avisa_chave_que_mistura_ugs_e_o_que_a_juncao_pelo_tempo_tira(cubos):
    mod, integ, e, _l = cubos
    p = _pago(mod)
    d = integ.diagnosticar(PID, {"principal": p, "tipo_a": "Pago", "chave": ["empenho"], "tempo": {"dim": "data_pg", "nivel": "mes"},
                                 "ligados": [{"cubo": e, "tipo": "Empenho", "chave": {"empenho": "empenho"}, "tempo": "data_do_empenho"}]})
    assert any("misturando" in a and "Unidade gestora" in a for a in d["avisos"]), d["avisos"]
    assert any("em outro mês" in a and "R$ 2.650,00" in a for a in d["avisos"]), d["avisos"]
    assert d["desenho"]["ligados"][0]["tempo"] == ["Data do pagamento", "Data do empenho", "mês"]
