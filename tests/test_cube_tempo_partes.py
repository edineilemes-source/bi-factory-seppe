"""Ano, Mês e Dia em colunas separadas viram uma data só. Dados sintéticos."""
from __future__ import annotations

import sqlite3

import pytest

import core.cube as cube
from core.cube import builder, integrar, tempo

PID = "prj-tempo-teste"
CSV = ("Ano;Dia;Mês;Nº Empenho;Liquidado;Total Pago\n"
       "2022;8;fev;1;3000;96\n2022;4;mar;2;600;93.9\n2023;18;abr;3;2701.62;-19.08\n"
       "2023;15;mai;1;10;abc\n2024;31;fev;1;10;5\n")


@pytest.fixture(autouse=True)
def raiz(tmp_path, monkeypatch):
    monkeypatch.setenv("BI_FACTORY_CUBE_ROOT", str(tmp_path))


def mapa_de(datas, outros):
    return ([{"coluna": c, "key": k, "label": lab, "papel": "tempo", "editor": True} for c, k, lab in datas] +
            [{"coluna": c, "key": k, "label": k, "papel": p, "grupo": k, "editor": True} for c, k, p in outros])


PAG = mapa_de([("Ano", "ano_do_pagamento", "Ano do pagamento"), ("Dia", "dia_do_pagamento", "Dia do pagamento"),
               ("Mês", "mes_do_pagamento", "Mês do pagamento")],
              [("Nº Empenho", "empenho", "dimensao"), ("Liquidado", "liquidado", "medida"), ("Total Pago", "pago", "medida")])


def construir(csv, mapa, nome="Pago"):
    man = cube.propor_cubo(PID, nome, "p.csv", csv.encode())
    return cube.construir(PID, man["id"], mapa)


def test_pagamento_ano_mes_dia():
    man = construir(CSV, PAG)
    t = {d["key"]: d["label"] for d in man["dimensions"] if d["kind"] == "tempo"}
    assert {"data_do_pagamento_ano": "Ano", "data_do_pagamento_quadrimestre": "Quadrimestre", "data_do_pagamento_mes": "Mês",
            "data_do_pagamento": "Data do pagamento"}.items() <= t.items()
    assert len(set(t.values())) == len(t)  # nada de Ano/Mês repetido: uma dimensão Tempo só
    td = man["time_dimension"]
    assert td["table"] == "dim_tempo" and [p["fk"] for p in td["roles"]] == ["data_do_pagamento_key"]
    r = cube.consultar(PID, man["id"], ["data_do_pagamento"], ["liquidado"])["rows"]
    assert {x["data_do_pagamento"]: x["liquidado"] for x in r} == {
        "2022-02-08": 3000, "2022-03-04": 600, "2023-04-18": 2701.62, "2023-05-15": 10, "": 10}
    assert any("1 de 5 linhas sem data" in a for a in man["warnings"])   # 31 de fevereiro não vira outra data
    assert any("1 valores não são números" in a for a in man["warnings"])  # "abc" não some em silêncio
    # reconstruir pelo mapeamento salvo dá o mesmo resultado
    de_novo = cube.construir(PID, man["id"])
    assert [d["key"] for d in de_novo["dimensions"]] == [d["key"] for d in man["dimensions"]]
    cube.aprovar(PID, man["id"])
    virt = {d["key"]: d["label"] for d in cube.modelo_editor(man)["allDimensions"] if d.get("virtual")}
    assert virt["data_do_pagamento_mesdoano"] == "Mês (jan–dez)" and virt["data_do_pagamento_diadomes"] == "Dia (1–31)"
    r = cube.perguntar(PID, man["id"], {"measures": [{"key": "liquidado"}], "groupBy": ["data_do_pagamento_diadomes"]})["rows"]
    assert {x["data_do_pagamento_diadomes"] for x in r} == {"08", "04", "18", "15", "(sem data)"}


def test_formatos_de_mes():
    assert [tempo.mes(v) for v in ("fev", "Fevereiro", "2", "02", "02 - fev", "MARÇO", "mar/22", "13", "x")] == [2, 2, 2, 2, 2, 3, 3, None, None]


def test_sem_dia_e_so_ano():
    m = construir("Ano;Mês;V;X\n2022;1;5;a\n2022;2;6;b\n", mapa_de([("Ano", "ano", "Ano"), ("Mês", "mes", "Mês")], [("V", "v", "medida")]))
    r = cube.consultar(PID, m["id"], ["data_mes"], ["v"])["rows"]
    assert {x["data_mes"] for x in r} == {"2022-01", "2022-02"}
    m = construir("Exercício;V\n2022;5\n2023;6\n", mapa_de([("Exercício", "exercicio", "Exercício")], [("V", "v", "medida")]))
    r = cube.consultar(PID, m["id"], ["data_ano"], ["v"])["rows"]
    assert {x["data_ano"] for x in r} == {"2022", "2023"}


def test_duas_datas_em_partes_e_data_completa():
    csv = "Ano Empenho;Mês Empenho;Ano Pagamento;Mês Pagamento;Data Liquidação;V\n2022;12;2023;1;05/01/2023;10\n"
    m = construir(csv, mapa_de([("Ano Empenho", "ae", "Ano do empenho"), ("Mês Empenho", "me", "Mês do empenho"),
                                ("Ano Pagamento", "ap", "Ano do pagamento"), ("Mês Pagamento", "mp", "Mês do pagamento"),
                                ("Data Liquidação", "liq", "Data da liquidação")], [("V", "v", "medida")]))
    dims = ["data_do_empenho_mes", "data_do_pagamento_mes", "liq"]
    r = cube.consultar(PID, m["id"], dims, ["v"])["rows"][0]
    assert [r[d] for d in dims] == ["2022-12", "2023-01", "2023-01-05"]


def test_integra_por_empenho_com_data_em_partes():
    emp = construir("Data;Num;V\n01/01/2022;1;100\n01/01/2022;2;200\n01/01/2023;3;300\n01/01/2023;1;400\n",
                    mapa_de([("Data", "data", "Data")], [("Num", "empenho", "dimensao"), ("V", "empenhado", "medida")]), "Empenho")
    pag = construir(CSV, PAG, "Pagamento")
    spec = {"principal": emp["id"], "chave": ["empenho"], "tipo_a": "Empenho",
            "ligados": [{"cubo": pag["id"], "chave": {"empenho": "empenho"}, "tipo": "Pagamento"}]}
    assert integrar.sugerir(PID, emp["id"], pag["id"])["ligados"][0]["datas"] == [{"key": "data_do_pagamento", "label": "Data do pagamento"}]
    man = integrar.construir_integrado(PID, spec)
    assert man["status"] == "proposta"
    nomes = [d["label"] for d in man["dimensions"]]
    assert len(set(nomes)) == len(nomes), nomes


def sql(man, q):
    con = sqlite3.connect(builder.pasta(PID, man["id"]) / "cube.sqlite")
    try:
        return con.execute(q).fetchall()
    finally:
        con.close()


def test_uma_tabela_tempo_e_a_fato_so_com_a_chave():
    man = construir(CSV, PAG)
    cols = [r[1] for r in sql(man, "PRAGMA table_info(fato_lancamentos)")]
    assert cols == ["data_do_pagamento_key", "empenho", "liquidado", "pago"]
    assert sql(man, "SELECT data_do_pagamento_key FROM fato_lancamentos ORDER BY rowid") == [(20220208,), (20220304,), (20230418,), (20230515,), (0,)]
    # uma linha para cada dia e para cada período maior, com chave própria
    n = dict(sql(man, "SELECT nivel, COUNT(*) FROM dim_tempo GROUP BY nivel"))
    assert n == {"sem data": 1, "ano": 2, "semestre": 4, "quadrimestre": 6, "trimestre": 8, "bimestre": 12, "mês": 24, "dia": 730}
    assert sql(man, "SELECT nome, ano, bimestre FROM dim_tempo WHERE tempo_key = 20223001") == [("2022 · 1º quadrimestre", "2022", "(sem data)")]
    assert sql(man, "SELECT quadrimestre, trimestre, bimestre, mes, semana, diadasemana FROM dim_tempo WHERE tempo_key = 20220208") == [
        ("2022 · 1º quadrimestre", "2022 · 1º trimestre", "2022 · 1º bimestre", "2022-02", "2022 · semana 06", "3-terça")]


def test_atributos_dos_periodos_maiores():
    d = lambda p: dict(zip(tempo.COLUNAS, tempo.linha_dim(p)))  # noqa: E731
    assert d("2022-Q2")["semestre"] == "(sem data)" and d("2022-Q2")["ano"] == "2022"  # maio–agosto atravessa os semestres
    assert (d("2022-B3")["semestre"], d("2022-B3")["quadrimestre"]) == ("2022 · 1º semestre", "2022 · 2º quadrimestre")
    assert (d("2022-T3")["semestre"], d("2022-T3")["quadrimestre"]) == ("2022 · 2º semestre", "(sem data)")
    ks = [r[0] for r in tempo.linhas_dim({"2020-01-01", "2030-01-01"})]
    assert len(set(ks)) == len(ks)


def test_fato_quadrimestral_aponta_para_o_quadrimestre():
    m = construir("Ano;Quadrimestre;V\n2022;1º quadrimestre;5\n2022;3º quadrimestre;7\n",
                  mapa_de([("Ano", "ano", "Ano"), ("Quadrimestre", "quad", "Quadrimestre")], [("V", "v", "medida")]))
    assert sql(m, "SELECT data_key FROM fato_lancamentos") == [(20223001,), (20223003,)]
    ks = {d["key"] for d in m["dimensions"]}
    assert "data_quadrimestre" in ks and not ks & {"data_semestre", "data_bimestre", "data_semana", "data_diadomes"}
    assert m["time_dimension"]["roles"][0]["grao"] == ["quadrimestre"]


def test_data_completa_com_ano_e_mes_redundantes_e_uma_data_so():
    csv = "Data;Ano;Mês;V\n08/02/2022;2022;fev;5\n04/03/2023;2023;mar;7\n"
    m = construir(csv, mapa_de([("Data", "data", "Data"), ("Ano", "ano", "Ano"), ("Mês", "mes", "Mês")], [("V", "v", "medida")]))
    assert [p["key"] for p in m["time_dimension"]["roles"]] == ["data"]


def test_varias_datas_usam_a_mesma_tabela_com_rotulos_distintos():
    m = construir("Data Empenho;Data Pagamento;V\n01/01/2022;05/02/2022;5\n",
                  mapa_de([("Data Empenho", "emp", "Data do empenho"), ("Data Pagamento", "pag", "Data do pagamento")], [("V", "v", "medida")]))
    assert [r[0] for r in sql(m, "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")] == ["dim_tempo", "fato_lancamentos"]
    r = {d["key"]: d["label"] for d in m["dimensions"]}
    assert r["emp_ano"] == "Ano — Data do empenho" and r["pag_ano"] == "Ano — Data do pagamento"
