"""Cubo integrado genérico (RH): Cadastro/Rubricas (principal) + Vantagens + Descontos,
ligados pela matrícula e pelo mês da competência. Dados sintéticos."""
from __future__ import annotations

import importlib

import pytest

PID = "prj-rh-teste"
CAD = "Competencia;Matricula;Nome;Cargo;Salario base\n" + "\n".join([
    "01/01/2025;100;Ana;Analista;5000,00",
    "01/01/2025;200;Bruno;Técnico;3000,00",
    "01/01/2025;300;Carla;Analista;5200,00",
    "01/02/2025;100;Ana;Analista;5000,00",
    "01/02/2025;200;Bruno;Técnico Sênior;3500,00",   # promovido em fevereiro
]) + "\n"
VAN = "Competencia;Matricula;Codigo;Valor\n" + "\n".join([
    "05/01/2025;100;V01;500,00",
    "05/01/2025;100;V02;200,00",
    "05/01/2025;200;V01;300,00",
    "05/02/2025;100;V01;500,00",
    "05/02/2025;200;V03;150,00",
    "05/02/2025;300;V01;400,00",    # Carla não está no cadastro de fevereiro: fica fora
    "05/01/2025;999;V01;100,00",    # matrícula inexistente: fica fora
]) + "\n"
DES = "Competencia;Matricula;Nome;Codigo;Valor\n" + "\n".join([
    "10/01/2025;100;Ana;D01;550,00",
    "10/01/2025;300;Carla;D01;570,00",
    "10/01/2025;300;Carla;D02;100,00",
    "10/02/2025;100;Ana;D01;550,00",
    "10/02/2025;200;Bruno;D01;380,00",
]) + "\n"


def _cubo(mod, nome, csv, mapa):
    m = mod.propor_cubo(PID, nome, nome + ".csv", csv.encode())
    return mod.construir(PID, m["id"], mapa)["id"]


@pytest.fixture()
def rh(tmp_path, monkeypatch):
    monkeypatch.setenv("BI_FACTORY_CUBE_ROOT", str(tmp_path))
    import core.cube as mod
    mod = importlib.reload(mod)
    from core.cube import integrar
    integrar = importlib.reload(integrar)
    t = {"papel": "tempo", "editor": True}
    cad = _cubo(mod, "Cadastro", CAD, [
        {"coluna": "Competencia", "key": "competencia", "label": "Competência", **t},
        {"coluna": "Matricula", "key": "matricula", "label": "Matrícula", "papel": "dimensao", "editor": True, "grupo": "Servidor", "parte": "codigo"},
        {"coluna": "Nome", "key": "nome", "label": "Servidor", "papel": "dimensao", "editor": True, "grupo": "Servidor", "parte": "descricao"},
        {"coluna": "Cargo", "key": "cargo", "label": "Cargo", "papel": "dimensao", "editor": True},
        {"coluna": "Salario base", "key": "salario", "label": "Salário base", "papel": "medida"}])
    van = _cubo(mod, "Vantagens", VAN, [
        {"coluna": "Competencia", "key": "competencia", "label": "Competência", **t},
        {"coluna": "Matricula", "key": "matricula", "label": "Matrícula", "papel": "dimensao", "editor": True},
        {"coluna": "Codigo", "key": "codigo", "label": "Código", "papel": "dimensao", "editor": True},
        {"coluna": "Valor", "key": "valor", "label": "Valor", "papel": "medida"}])
    des = _cubo(mod, "Descontos", DES, [
        {"coluna": "Competencia", "key": "competencia", "label": "Competência", **t},
        {"coluna": "Matricula", "key": "matricula", "label": "Matrícula", "papel": "dimensao", "editor": True},
        {"coluna": "Nome", "key": "nome", "label": "Servidor", "papel": "dimensao", "editor": True},
        {"coluna": "Codigo", "key": "codigo", "label": "Código", "papel": "dimensao", "editor": True},
        {"coluna": "Valor", "key": "valor", "label": "Valor", "papel": "medida"}])
    return mod, integrar, cad, van, des


def _spec(cad, van, des, **kw):
    return {"principal": cad, "chave": ["matricula"], "tipo_a": "Servidor",
            "tempo": {"dim": "competencia", "nivel": "mes"},
            "ligados": [{"cubo": van, "chave": {"matricula": "matricula"}, "tempo": "competencia", "tipo": "Vantagem"},
                        {"cubo": des, "chave": {"matricula": "matricula"}, "tempo": "competencia", "tipo": "Desconto"}],
            "name": "Folha integrada", **kw}


def test_sugere_matricula_comum_aos_tres(rh):
    mod, integ, cad, van, des = rh
    s = integ.sugerir(PID, cad, ligados=[van, des])
    assert s["chave_principal"][0] == "matricula"
    assert [x["mapa"]["matricula"] for x in s["ligados"]] == ["matricula", "matricula"]


def test_diagnostico_por_cubo(rh):
    mod, integ, cad, van, des = rh
    d = integ.diagnosticar(PID, _spec(cad, van, des))
    assert d["principal"]["itens"] == 5  # servidor × mês
    v, ds = d["ligados"]
    assert (v["tipo"], v["ligadas"], v["fora"], v["totais_fora"]) == ("Vantagem", 5, 2, {"valor": 500.0})
    assert (ds["tipo"], ds["ligadas"], ds["fora"]) == ("Desconto", 5, 0)
    assert ds["dimensoes"] == ["Código"]  # "Servidor" (nome) é dimensão comum, vem do cadastro


def test_fato_servidor_mes_com_vantagens_e_descontos(rh):
    mod, integ, cad, van, des = rh
    man = integ.construir_integrado(PID, _spec(cad, van, des))
    assert man["source"]["rows"] == 5
    conc = {(c["cubo"], c["medida"]): c for c in man["integracao"]["conciliacao"]}
    assert all(c["ok"] for c in conc.values())
    assert conc[("Vantagem", "Valor — Vantagem")]["fora"] == 500.0  # dois nomes iguais ganham o assunto
    mod.aprovar(PID, man["id"], "t")
    dims = {d["label"]: d["key"] for d in man["dimensions"]}
    meds = {m["label"]: m["key"] for m in man["measures"]}
    assert {"Mês de referência", "Cargo", "Tem vantagem?", "Tem desconto?", "Código (vantagem)", "Código (desconto)"} <= set(dims), dims
    assert {"Salário base", "Valor — Vantagem", "Valor — Desconto", "Nº de vantagens", "Nº de descontos", "Nº de servidor × mês"} <= set(meds)
    r = mod.perguntar(PID, man["id"], {"measures": [{"key": meds["Salário base"]}, {"key": meds["Valor — Vantagem"]},
                                                   {"key": meds["Valor — Desconto"]}, {"key": meds["Nº de vantagens"]}],
                                       "groupBy": [dims["Mês de referência"], dims["Matrícula"]]})
    tab = {(x[dims["Mês de referência"]], x[dims["Matrícula"]]): (x["m0"], x["m1"], x["m2"], x["m3"]) for x in r["rows"]}
    assert tab == {("2025-01", "100"): (5000.0, 700.0, 550.0, 2), ("2025-01", "200"): (3000.0, 300.0, 0.0, 1),
                   ("2025-01", "300"): (5200.0, 0.0, 670.0, 0), ("2025-02", "100"): (5000.0, 500.0, 550.0, 1),
                   ("2025-02", "200"): (3500.0, 150.0, 380.0, 1)}
    # o cargo vem do cadastro daquele mês (promoção em fevereiro)
    r = mod.perguntar(PID, man["id"], {"measures": [{"key": meds["Valor — Desconto"]}], "groupBy": [dims["Cargo"]],
                                       "filters": {dims["Matrícula"]: ["200"]}})
    assert {x[dims["Cargo"]]: x["m0"] for x in r["rows"]} == {"Técnico": 0.0, "Técnico Sênior": 380.0}
    # código da vantagem: único no mês ou "(vários)"
    r = mod.perguntar(PID, man["id"], {"measures": [{"key": meds["Valor — Vantagem"]}], "groupBy": [dims["Código (vantagem)"]]})
    assert {x[dims["Código (vantagem)"]]: x["m0"] for x in r["rows"]} == {"(vários)": 700.0, "V01": 800.0, "V03": 150.0, "(sem vantagem)": 0.0}


def test_fato_por_lancamento_cada_vantagem_e_desconto(rh):
    mod, integ, cad, van, des = rh
    man = integ.construir_integrado(PID, _spec(cad, van, des, grao="lancamento"))
    assert man["source"]["rows"] == 5 + 5 + 5
    mod.aprovar(PID, man["id"], "t")
    dims = {d["label"]: d["key"] for d in man["dimensions"]}
    meds = {m["label"]: m["key"] for m in man["measures"]}
    r = mod.perguntar(PID, man["id"], {"measures": [{"key": meds["Valor — Vantagem"]}],
                                       "groupBy": [dims["Servidor"], dims["Código (vantagem)"]],
                                       "filters": {dims["Tipo de lançamento"]: ["Vantagem"]}})
    assert {(x[dims["Servidor"]], x[dims["Código (vantagem)"]]): x["m0"] for x in r["rows"]} == {
        ("Ana", "V01"): 1000.0, ("Ana", "V02"): 200.0, ("Bruno", "V01"): 300.0, ("Bruno", "V03"): 150.0}


def test_validacoes_genericas(rh):
    mod, integ, cad, van, des = rh
    s = _spec(cad, van, des)
    s["ligados"][1]["tipo"] = "Vantagem"
    with pytest.raises(ValueError, match="nome diferente"):
        integ.diagnosticar(PID, s)
    s = _spec(cad, van, des)
    s["ligados"][0]["chave"] = {}
    with pytest.raises(ValueError, match="campo correspondente"):
        integ.diagnosticar(PID, s)
    s = _spec(cad, van, des)
    s["ligados"].append(dict(s["ligados"][0]))
    with pytest.raises(ValueError, match="duas vezes"):
        integ.diagnosticar(PID, s)
