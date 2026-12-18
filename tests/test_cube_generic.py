"""Cubo genérico por projeto: proposta, construção, aprovação e consulta.

Somente dados sintéticos em diretório temporário; nenhum dado real ou pessoal.
"""
from __future__ import annotations

import importlib

import pytest


@pytest.fixture()
def cube(tmp_path, monkeypatch):
    monkeypatch.setenv("BI_FACTORY_CUBE_ROOT", str(tmp_path))
    import core.cube as mod
    return importlib.reload(mod)


FOLHA = (
    "Competência;Secretaria;Vínculo;CPF;Remuneração Bruta;Descontos;Matrícula\n"
    "01/01/2025;Saúde;Efetivo;529.982.247-25;1.000,00;100,00;1001\n"
    "01/01/2025;SAÚDE;Comissionado;111.444.777-35;3.000,00;600,00;1002\n"
    "01/02/2025;Educação;Efetivo;529.982.247-25;2.000,00;200,00;1001\n"
    "01/02/2026;Educação;Efetivo;390.533.447-05;4.000,00;400,00;1003\n"
).encode("utf-8")

DESPESA = (
    "Ano;Órgão;Data;Fonte;Categoria;Elemento Despesa;Fornecedor;CNPJ;Total Empenhado;Total Liquidado;Total Pago\n"
    "2025;SECRETARIA A;10/03/2025;Recursos não vinculados de Impostos;33903916;Outros Serviços de Terceiros - PJ;EMPRESA X LTDA;11222333000181;100.00;80.00;50.00\n"
    "2025;SECRETARIA B;11/03/2025;Transferências do SUS;44905208;Equipamentos e Material Permanente;EMPRESA Y LTDA;11444777000161;300.00;300.00;300.00\n"
    "2026;SECRETARIA A;02/01/2026;Recursos não vinculados de Impostos;31901101;Vencimentos e Vantagens Fixas;SERVIDOR;00052998224725;500.00;500.00;450.00\n"
).encode("utf-8")


def test_folha_generica_sem_pacote(cube):
    man = cube.propor_cubo("prj-folha-teste", "Folha", "folha.csv", FOLHA)
    papeis = {m["coluna"]: m["papel"] for m in man["mapping"]}
    assert papeis["Competência"] == "tempo"
    assert papeis["Remuneração Bruta"] == "medida"
    assert papeis["Descontos"] == "medida"
    assert papeis["CPF"] == "chave"
    assert papeis["Secretaria"] == "dimensao"
    assert man["status"] == "rascunho"
    # CPF nunca aparece inteiro no manifesto
    cpf = next(p for p in man["profile"] if p["coluna"] == "CPF")
    assert all("***" in a for a in cpf["amostras"])

    man = cube.construir("prj-folha-teste", man["id"])
    assert man["status"] == "proposta"
    dims = {d["key"]: d for d in man["dimensions"]}
    assert dims["secretaria"]["cardinality"] == 2, "Saúde e SAÚDE são o mesmo membro"
    assert dims["cpf_tipo"]["editor"] is True
    assert "competencia_mes" in man["editor"]["dimensions"]

    with pytest.raises(PermissionError):
        cube.linhas_editor("prj-folha-teste", man["id"])
    cube.aprovar("prj-folha-teste", man["id"], "teste")

    r = cube.consultar("prj-folha-teste", man["id"], ["secretaria"], ["remuneracao_bruta", "lancamentos"])
    tot = {x["secretaria"]: x for x in r["rows"]}
    assert tot["Saúde"]["remuneracao_bruta"] == 4000.0
    assert tot["Educação"]["lancamentos"] == 2

    rows = cube.linhas_editor("prj-folha-teste", man["id"])
    assert rows["model"]["cumulative"] is False
    assert sum(rows["measures"]["remuneracao_bruta"]) == 10000.0
    assert any(d["key"] == "secretaria" for d in rows["model"]["dimensions"])


def test_contabilidade_publica_com_pacote(cube):
    man = cube.propor_cubo("prj-conta-teste", "Despesa", "despesa.csv", DESPESA, "contabilidade_publica")
    conceitos = {m["coluna"]: m["conceito"] for m in man["mapping"]}
    assert conceitos["Categoria"] == "natureza_despesa", "reconhecido pelo padrão dos valores"
    assert conceitos["Total Liquidado"] == "valor_liquidado"
    man = cube.construir("prj-conta-teste", man["id"])
    keys = {d["key"] for d in man["dimensions"]}
    assert {"categoria_economica", "grupo_despesa", "modalidade_aplicacao", "grupo_fonte"} <= keys
    assert {m["key"] for m in man["measures"]} >= {"a_pagar", "pct_pago", "lancamentos"}
    assert any(h["key"] == "natureza" for h in man["hierarchies"])
    cube.aprovar("prj-conta-teste", man["id"])
    r = cube.consultar("prj-conta-teste", man["id"], ["grupo_despesa"], ["valor_empenhado", "a_pagar", "pct_pago"])
    g = {x["grupo_despesa"]: x for x in r["rows"]}
    assert g["Investimentos"]["valor_empenhado"] == 300.0
    assert g["Outras Despesas Correntes"]["a_pagar"] == 30.0
    assert abs(g["Pessoal e Encargos Sociais"]["pct_pago"] - 0.9) < 1e-9
    tipos = cube.consultar("prj-conta-teste", man["id"], ["documento_credor_tipo"], ["lancamentos"])["rows"]
    assert {t["documento_credor_tipo"] for t in tipos} == {"Pessoa jurídica", "Pessoa física"}


def test_consulta_rejeita_identificadores_fora_do_manifesto(cube):
    man = cube.construir("prj-folha-teste", cube.propor_cubo("prj-folha-teste", "F", "f.csv", FOLHA)["id"])
    with pytest.raises(ValueError):
        cube.consultar("prj-folha-teste", man["id"], ['x"; DROP TABLE fato; --'])
    with pytest.raises(ValueError):
        cube.consultar("prj-folha-teste", man["id"], [], ["inexistente"])
    with pytest.raises(ValueError):
        cube.construir("prj-folha-teste", man["id"], [{"coluna": "Secretaria", "papel": "dimensao", "key": "Bad Key"}])
    with pytest.raises(ValueError):
        cube.carregar("../etc", man["id"])


def test_lista_somente_aprovados(cube):
    a = cube.construir("prj-folha-teste", cube.propor_cubo("prj-folha-teste", "A", "a.csv", FOLHA)["id"])
    cube.construir("prj-folha-teste", cube.propor_cubo("prj-folha-teste", "B", "b.csv", FOLHA)["id"])
    cube.aprovar("prj-folha-teste", a["id"])
    aprovados = cube.listar(somente_aprovados=True)
    assert [c["id"] for c in aprovados] == [a["id"]]
    assert len(cube.listar("prj-folha-teste")) == 2


def test_campos_agrupados_em_dimensoes_com_codigo_e_descricao():
    from core.cube.profile import agrupar, grupo_de
    assert grupo_de("Código Unidade Gestora") == ("Unidade Gestora", "codigo")
    assert grupo_de("Nome Unidade Gestora") == ("Unidade Gestora", "descricao")
    assert grupo_de("Número Empenho") == ("Empenho", "codigo")
    assert grupo_de("Credor") == ("Credor", "")
    mapa = [{"coluna": "Código Unidade Gestora", "papel": "dimensao", "label": "x"},
            {"coluna": "Nome Unidade Gestora", "papel": "dimensao", "label": "x"},
            {"coluna": "Número Empenho", "papel": "degenerada", "label": "x"},
            {"coluna": "Data Empenho", "papel": "tempo", "label": "Data do movimento"},
            {"coluna": "Empenhado", "papel": "medida", "label": "Empenhado"}]
    agrupar(mapa)
    rot = {m["coluna"]: (m.get("grupo"), m.get("parte"), m["label"]) for m in mapa}
    assert rot["Código Unidade Gestora"] == ("Unidade Gestora", "codigo", "Unidade Gestora (código)")
    assert rot["Nome Unidade Gestora"] == ("Unidade Gestora", "descricao", "Unidade Gestora")
    assert rot["Número Empenho"] == ("Empenho", "codigo", "Empenho")
    assert rot["Data Empenho"] == ("Tempo", "data", "Data Empenho")
    assert rot["Empenhado"] == (None, None, "Empenhado")
