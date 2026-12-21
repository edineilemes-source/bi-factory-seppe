"""Pergunta do gráfico executada no cubo: séries por dimensão, top N no total e dentro
de cada grupo, "Demais", contagem distinta e % do total. Dados sintéticos."""
from __future__ import annotations

import importlib

import pytest

PID = "prj-pergunta-teste"
# 2 anos, 3 UGs, contratos e empenhos; números de empenho recomeçam a cada ano
CSV = "Data;Cod UG;Nome UG;Contrato;Numero;Valor\n" + "\n".join([
    "10/01/2024;01;Saúde;C1;1;100,00",
    "11/01/2024;01;Saúde;C1;1;50,00",     # reforço do mesmo empenho
    "12/02/2024;01;Saúde;C2;2;300,00",
    "12/02/2024;02;Educação;C3;1;400,00",
    "15/03/2024;03;Obras;C4;1;20,00",
    "10/01/2025;01;Saúde;C1;1;80,00",
    "10/01/2025;02;Educação;C5;1;900,00",
    "11/01/2025;02;Educação;C6;2;10,00",
    "12/02/2025;03;Obras;C7;1;500,00",
    "13/02/2025;03;Obras;C7;1;-100,00",   # anulação
]) + "\n"


@pytest.fixture()
def cubo(tmp_path, monkeypatch):
    monkeypatch.setenv("BI_FACTORY_CUBE_ROOT", str(tmp_path))
    import core.cube as mod
    mod = importlib.reload(mod)
    man = mod.propor_cubo(PID, "Empenhos", "emp.csv", CSV.encode("utf-8"))
    mapa = [
        {"coluna": "Data", "key": "data", "label": "Data", "papel": "tempo", "editor": True},
        {"coluna": "Cod UG", "key": "ug_codigo", "label": "UG (código)", "papel": "dimensao", "editor": True, "grupo": "UG", "parte": "codigo"},
        {"coluna": "Nome UG", "key": "ug", "label": "UG", "papel": "dimensao", "editor": True, "grupo": "UG", "parte": "descricao"},
        {"coluna": "Contrato", "key": "contrato", "label": "Contrato", "papel": "dimensao", "editor": True, "grupo": "Contrato", "parte": "codigo"},
        {"coluna": "Numero", "key": "empenho", "label": "Empenho", "papel": "dimensao", "editor": True, "grupo": "Empenho", "parte": "codigo"},
        {"coluna": "Valor", "key": "valor", "label": "Valor empenhado", "papel": "medida"},
    ]
    man = mod.construir(PID, man["id"], mapa)
    mod.aprovar(PID, man["id"], "teste")
    return mod, man["id"]


def _ask(cubo, **p):
    mod, cid = cubo
    return mod.perguntar(PID, cid, p)


VALOR = [{"key": "valor"}]


def test_valor_por_ano_quebrado_por_ug_top2_e_demais(cubo):
    r = _ask(cubo, measures=VALOR, groupBy=["data_ano"], splitBy="ug_codigo", limit={"n": 2, "others": True})
    assert r["series"] == ["02", "01"]  # Educação 1310, Saúde 530; Obras 420 vira Demais
    tab = {(x["data_ano"], x["ug_codigo"]): x["m0"] for x in r["rows"]}
    assert tab[("2024", "01")] == 450 and tab[("2025", "02")] == 910
    assert tab[("2024", "Demais")] == 20 and tab[("2025", "Demais")] == 400
    nomes = {x["ug_codigo"]: x.get("ug_codigo__desc") for x in r["rows"]}
    assert nomes["01"] == "Saúde"  # código volta com a descrição da UG


def test_maiores_contratos_do_ano(cubo):
    r = _ask(cubo, measures=VALOR, groupBy=["contrato"], filters={"data_ano": ["2025"]}, limit={"n": 2, "others": True})
    assert [(x["contrato"], x["m0"]) for x in r["rows"]] == [("C5", 900), ("C7", 400), ("Demais", 90)]


def test_ugs_com_mais_empenhos_contagem_distinta(cubo):
    r = _ask(cubo, measures=[{"calc": "distinct", "of": ["empenho", "data_ano"]}, {"calc": "count"}],
             groupBy=["ug"], limit={"n": 10})
    tab = {x["ug"]: (x["m0"], x["m1"]) for x in r["rows"]}
    # Saúde: empenhos (1,2024),(2,2024),(1,2025) = 3 distintos em 4 lançamentos
    assert tab["Saúde"] == (3, 4) and tab["Educação"] == (3, 3) and tab["Obras"] == (2, 3)
    assert r["measures"][0]["label"] == "Nº de Empenho (por Ano)"


def test_maior_contrato_dentro_de_cada_ano(cubo):
    r = _ask(cubo, measures=VALOR, groupBy=["data_ano", "ug", "contrato"], limit={"n": 1, "within": ["data_ano"]})
    assert [(x["data_ano"], x["ug"], x["contrato"], x["m0"]) for x in r["rows"]] == [
        ("2024", "Educação", "C3", 400), ("2025", "Educação", "C5", 900)]
    r = _ask(cubo, measures=VALOR, groupBy=["data_ano", "contrato"], limit={"n": 1, "within": ["data_ano"], "others": True})
    assert {(x["data_ano"], x["contrato"]): x["m0"] for x in r["rows"]}[("2024", "Demais")] == 470


def test_percentual_e_media_e_ordem_natural(cubo):
    r = _ask(cubo, measures=[{"key": "valor", "share": True}, {"key": "valor", "calc": "avg"}], groupBy=["data_ano"])
    assert [x["data_ano"] for x in r["rows"]] == ["2024", "2025"]  # sem limite: ordem do eixo
    assert round(r["rows"][0]["m0"] + r["rows"][1]["m0"], 6) == 1
    assert r["measures"][0]["format"] == "percent" and r["measures"][1]["label"] == "Média de Valor empenhado"


def test_validacoes(cubo):
    with pytest.raises(ValueError):
        _ask(cubo, measures=VALOR, groupBy=["inexistente"])
    with pytest.raises(ValueError):
        _ask(cubo, measures=VALOR, groupBy=["ug"], splitBy="ug")
    with pytest.raises(ValueError):
        _ask(cubo, measures=VALOR, groupBy=["ug"], limit={"n": 1, "within": ["ug"]})
    with pytest.raises(ValueError):
        _ask(cubo, measures=[{"calc": "distinct", "of": []}], groupBy=["ug"])
    with pytest.raises(ValueError):
        _ask(cubo, measures=[{"key": "valor; DROP TABLE fato"}], groupBy=["ug"])
    mod, cid = cubo
    assert any(d["key"] == "contrato" for d in mod.modelo_editor(mod.carregar(PID, cid))["allDimensions"])


def test_limite_maiores_independe_da_ordem_do_eixo(cubo):
    # eixo em ordem natural (ano crescente), mas as séries são as MAIORES UGs
    r = _ask(cubo, measures=VALOR, groupBy=["data_ano"], splitBy="ug_codigo", sort={"by": None, "desc": False},
             limit={"n": 1, "desc": True})
    assert r["series"] == ["02"]
    assert [x["data_ano"] for x in r["rows"]] == ["2024", "2025"]
    r = _ask(cubo, measures=VALOR, groupBy=["ug"], limit={"n": 1, "desc": False})
    assert r["rows"][0]["ug"] == "Obras"
    # sem "desc" no limite e eixo em ordem natural: continua sendo "os maiores"
    r = _ask(cubo, measures=VALOR, groupBy=["data_ano"], splitBy="ug_codigo", sort={"by": None, "desc": False}, limit={"n": 1})
    assert r["series"] == ["02"]


def test_ignorar_em_branco(tmp_path, monkeypatch):
    monkeypatch.setenv("BI_FACTORY_CUBE_ROOT", str(tmp_path))
    import core.cube as mod
    mod = importlib.reload(mod)
    csv = "Contrato;Valor\nC1;10,00\n;500,00\nC2;20,00\n"
    man = mod.propor_cubo(PID, "B", "b.csv", csv.encode("utf-8"))
    man = mod.construir(PID, man["id"], [{"coluna": "Contrato", "key": "contrato", "label": "Contrato", "papel": "dimensao", "editor": True},
                                         {"coluna": "Valor", "key": "valor", "label": "Valor", "papel": "medida"}])
    mod.aprovar(PID, man["id"], "t")
    r = mod.perguntar(PID, man["id"], {"measures": VALOR, "groupBy": ["contrato"], "limit": {"n": 5}})
    assert r["rows"][0]["contrato"] == "(não informado)"
    r = mod.perguntar(PID, man["id"], {"measures": VALOR, "groupBy": ["contrato"], "limit": {"n": 5}, "skipBlank": True})
    assert [x["contrato"] for x in r["rows"]] == ["C2", "C1"]


def test_varios_valores_e_meses_comparando_anos(cubo):
    mod, cid = cubo
    man = mod.carregar(PID, cid)
    assert any(d["key"] == "data_mesdoano" and d["label"].startswith("Mês (jan–dez)") for d in mod.modelo_editor(man)["allDimensions"])
    # vários valores no mesmo gráfico (empenhado, liquidado, pago...): aqui valor, lançamentos e distintos
    r = _ask(cubo, measures=[{"key": "valor"}, {"calc": "count"}, {"calc": "distinct", "of": ["contrato"]}], groupBy=["data_ano"])
    assert [m["id"] for m in r["measures"]] == ["m0", "m1", "m2"]
    assert {x["data_ano"]: (x["m0"], x["m1"], x["m2"]) for x in r["rows"]}["2024"] == (870.0, 5, 4)
    # mês a mês comparando anos: eixo = mês (jan–dez), séries = ano
    r = _ask(cubo, measures=VALOR, groupBy=["data_mesdoano"], splitBy="data_ano", sort={"by": None, "desc": False})
    tab = {(x["data_mesdoano"], x["data_ano"]): x["m0"] for x in r["rows"]}
    assert tab[("01", "2024")] == 150 and tab[("01", "2025")] == 990 and tab[("02", "2025")] == 400
    with pytest.raises(ValueError):
        _ask(cubo, measures=[{"key": "valor"}] * 9, groupBy=["data_ano"])
