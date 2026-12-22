"""Fluxo Ensinar o assunto, ponta a ponta, com planilha sintética (sem dados reais)."""
import base64, datetime, io, json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))
import test_domain_integration as _tdi  # noqa: E402


def planilha():
    import openpyxl
    wb = openpyxl.Workbook(); ws = wb.active
    ws.append(["NR_EMP", "DT_EMP", "CD_UG", "NM_UG", "VL_TOT", "XPTO", "CPF_CREDOR"])
    for i in range(40):
        ws.append([i + 1, datetime.date(2025, 1 + i % 12, 2), ["01", "02"][i % 2],
                   ["Secretaria A", "Secretaria B"][i % 2] if i != 5 else "SECRETARIA a antiga", 100.0 + i, "x", "123.456.789-09"])
    for _ in range(5):
        ws.append([None, None, "01", "Secretaria A", 0, "x", None])
    ws.append([1, datetime.date(2025, 1, 2), "01", "Secretaria A", 100.0, "x", "123.456.789-09"])  # duplicada da 1ª
    b = io.BytesIO(); wb.save(b); return b.getvalue()


class TeachFlowTests(unittest.TestCase):
    setUp = _tdi.DomainIntegrationTests.setUp

    def test_fluxo_completo(self):
        import bi_data_intake as intake, bi_teach as t
        from core import cube
        with patch.dict("os.environ", {"BI_FACTORY_CUBE_ROOT": str(Path(self.tmp.name) / "cubes")}):
            a = intake.intake(self.pid, {"mode": "new", "theme": "Prestação de contas", "subject": "Empenho",
                                         "filename": "emp.xlsx", "base64": base64.b64encode(planilha()).decode()})
            s = t.criar(self.pid, {"analysis_ids": [a["analysis_id"]]})
            cols = {c["coluna"]: c for c in s["colunas"]}
            self.assertEqual(cols["NR_EMP"]["nome_claro"], "Número empenho")
            self.assertEqual(cols["VL_TOT"]["nome_claro"], "Valor total")
            self.assertEqual(cols["XPTO"]["siglas"], ["XPTO"])
            self.assertEqual(cols["CPF_CREDOR"]["exemplos"], ["***.***.***-**"])
            ach = {x["id"].split(":")[0]: x for x in s["achados"]}
            self.assertEqual(ach["linhas_sem_valor"]["linhas"], 5)
            self.assertEqual(ach["linhas_duplicadas"]["linhas"], 1 + 4)  # 1 duplicada + 4 repetições das linhas sem valor
            self.assertIn("codigo_varios_nomes", ach)
            s = t.salvar_traducao(self.pid, s["id"], {"glossario": {"XPTO": "indicador interno"}})
            self.assertEqual(next(c for c in s["colunas"] if c["coluna"] == "XPTO")["nome_claro"], "Indicador interno")
            self.assertEqual(t.glossario(self.pid)["xpto"], "indicador interno")
            dec = {x["id"]: ("excluir" if x["id"] == "linhas_sem_valor" else "padronizar" if x["id"].startswith("codigo_varios") else "manter") for x in s["achados"]}
            s = t.salvar_limpeza(self.pid, s["id"], {"decisoes": dec})
            s = t.salvar_contexto(self.pid, s["id"], {"grao": "cada linha é um empenho", "narrativa": "Empenhos da prefeitura."})
            pr = t.montar_prompt(self.pid, s["id"])["prompt"]
            self.assertIn("cada linha é um empenho", pr); self.assertIn("XPTO = indicador interno", pr)
            self.assertNotIn("123.456.789-09", pr)
            resposta = "Claro! Segue:\n```json\n" + json.dumps({"assunto": "Empenhos", "resumo": "r", "grao": "empenho", "campos": [
                {"coluna": "NR_EMP", "nome_claro": "Número do empenho", "tipo": "codigo", "dimensao": "Empenho", "confianca": 90},
                {"coluna": "DT_EMP", "nome_claro": "Data do empenho", "tipo": "data", "confianca": 95},
                {"coluna": "CD_UG", "nome_claro": "Código da UG", "tipo": "codigo", "dimensao": "Unidade gestora", "confianca": 0.9},
                {"coluna": "NM_UG", "nome_claro": "Nome da UG", "tipo": "descricao", "dimensao": "Unidade gestora"},
                {"coluna": "VL_TOT", "nome_claro": "Valor empenhado", "tipo": "valor", "confianca": 95},
                {"coluna": "XPTO", "tipo": "nao_usar"}, {"coluna": "Inexistente", "tipo": "valor"}]}) + "\n```"
            s = t.receber_resposta(self.pid, s["id"], {"texto": resposta})
            cat = s["catalogo"]
            self.assertEqual(cat["status"], "proposto")
            self.assertTrue(any("Inexistente" in w for w in cat["avisos"]))
            self.assertTrue(any("CPF_CREDOR" in w for w in cat["avisos"]))
            self.assertEqual(next(c for c in cat["campos"] if c["coluna"] == "CD_UG")["confianca"], 90)
            with self.assertRaises(ValueError):
                t.aprovar_catalogo(self.pid, s["id"], {})
            s = t.aprovar_catalogo(self.pid, s["id"], {"confirm": True, "campos": [{"coluna": "CPF_CREDOR", "tipo": "documento", "dimensao": "Credor"}]})
            man = t.criar_cubo(self.pid, s["id"], {})
            self.assertEqual(man["source"]["rows"], 41)  # 46 - 5 sem valor
            labels = {d["label"] for d in man["dimensions"]}
            self.assertTrue({"Unidade gestora", "Unidade gestora (código)", "Empenho"} <= labels, labels)
            ug = next(d for d in man["dimensions"] if d["label"] == "Unidade gestora")
            self.assertEqual(ug["cardinality"], 2)  # nome antigo padronizado
            med = next(m for m in man["measures"] if m["label"] == "Valor empenhado")
            r = cube.consultar(self.pid, man["id"], [], [med["key"]])
            self.assertAlmostEqual(r["rows"][0][med["key"]], sum(100.0 + i for i in range(40)) + 100.0)
            # memória: nova sessão já chega com os nomes aprendidos
            s2 = t.criar(self.pid, {"analysis_ids": [a["analysis_id"]]})
            c2 = {c["coluna"]: c for c in s2["colunas"]}
            self.assertTrue(c2["VL_TOT"]["aprendido"]); self.assertEqual(c2["VL_TOT"]["nome_claro"], "Valor empenhado")
            self.assertIn("Valor empenhado", t.montar_prompt(self.pid, s2["id"])["prompt"])
            # etapa 6: data com o nome claro; correção reconstrói o MESMO cubo, quantas vezes for preciso
            self.assertIn("Data do empenho", {d["label"] for d in man["dimensions"]})
            cube.aprovar(self.pid, man["id"], "teste")
            r1 = t.corrigir_cubo(self.pid, s["id"], {"campos": [{"coluna": "NR_EMP", "tipo": "nao_usar"},
                                                                {"coluna": "NM_UG", "tipo": "descricao", "dimensao": "Órgão"},
                                                                {"coluna": "CD_UG", "tipo": "codigo", "dimensao": "Órgão"}]})
            m1 = r1["cubo"]
            self.assertEqual(m1["id"], man["id"])
            self.assertEqual(m1["status"], "proposta")  # voltou para revisão
            labels = {d["label"] for d in m1["dimensions"]}
            self.assertNotIn("Empenho", labels); self.assertTrue({"Órgão", "Órgão (código)"} <= labels, labels)
            self.assertEqual(r1["sessao"]["cubo"]["reconstrucoes"], 1)
            r2 = t.corrigir_cubo(self.pid, s["id"], {"campos": [{"coluna": "NR_EMP", "tipo": "codigo", "dimensao": "Empenho"}]})
            self.assertEqual(r2["cubo"]["id"], man["id"])
            self.assertIn("Empenho", {d["label"] for d in r2["cubo"]["dimensions"]})
            self.assertEqual(len([c for c in cube.listar(self.pid) if c.get("teach_session") == s["id"]]), 1)
            with self.assertRaises(ValueError):
                t.corrigir_cubo(self.pid, s["id"], {"campos": []})

    def test_rodadas_de_perguntas(self):
        import bi_data_intake as intake, bi_teach as t
        with patch.dict("os.environ", {"BI_FACTORY_CUBE_ROOT": str(Path(self.tmp.name) / "cubes")}):
            a = intake.intake(self.pid, {"mode": "new", "theme": "Contas", "subject": "Empenho",
                                         "filename": "emp.xlsx", "base64": base64.b64encode(planilha()).decode()})
            sid = t.criar(self.pid, {"analysis_ids": [a["analysis_id"]]})["id"]
            def resposta(perguntas, resumo="r"):
                return json.dumps({"assunto": "Empenhos", "resumo": resumo, "perguntas": perguntas, "campos": [
                    {"coluna": "NR_EMP", "tipo": "codigo", "dimensao": "Empenho"}, {"coluna": "DT_EMP", "tipo": "data"},
                    {"coluna": "CD_UG", "tipo": "codigo", "dimensao": "UG"}, {"coluna": "NM_UG", "tipo": "descricao", "dimensao": "UG"},
                    {"coluna": "VL_TOT", "tipo": "valor"}, {"coluna": "XPTO", "tipo": "nao_usar"}, {"coluna": "CPF_CREDOR", "tipo": "documento", "dimensao": "Credor"}]})
            with self.assertRaises(ValueError):
                t.complementar(self.pid, sid, {"complemento": "x"})  # sem catálogo ainda
            self.assertNotIn("Rodada", t.montar_prompt(self.pid, sid)["prompt"])
            r1 = resposta(["O valor está em centavos?", {"pergunta": "Há 2021?"}])
            s = t.receber_resposta(self.pid, sid, {"texto": r1})
            self.assertEqual(s["catalogo"]["perguntas"], ["O valor está em centavos?", "Há 2021?"])
            with self.assertRaises(ValueError):
                t.complementar(self.pid, sid, {"respostas": [{"pergunta": "Há 2021?", "resposta": "  "}]})
            # rascunho não abre rodada; é substituído, não duplicado
            t.salvar_respostas(self.pid, sid, {"respostas": [{"pergunta": "O valor está em centavos?", "resposta": "acho"}]})
            x = t.complementar(self.pid, sid, {"respostas": [{"pergunta": "O valor está em centavos?", "resposta": "Não, em reais."}],
                                               "complemento": "Só despesa do Executivo.",
                                               "campos": [{"coluna": "XPTO", "tipo": "descricao", "dimensao": "Indicador"}]})
            self.assertEqual([(r["n"], r["status"]) for r in x["sessao"]["rodadas"]], [(1, "aguardando")])
            pr = x["prompt"]["prompt"]
            for trecho in ("Não, em reais.", "Só despesa do Executivo.", "Catálogo atual", "XPTO: dimensao = Indicador, tipo = descricao"):
                self.assertIn(trecho, pr)
            self.assertNotIn("Resposta: acho", pr)
            self.assertIn("- Há 2021?", pr.split("preferiu não responder")[1])
            with self.assertRaisesRegex(ValueError, "mesma resposta"):
                t.receber_resposta(self.pid, sid, {"texto": r1})
            s = t.receber_resposta(self.pid, sid, {"texto": resposta(["O valor está em centavos?", "Dúvida nova?"], "r2")})
            self.assertEqual(s["catalogo"]["perguntas"], ["Dúvida nova?"])  # a já respondida não volta
            self.assertEqual(s["rodadas"][0]["status"], "incorporada")
            xp = next(c for c in s["catalogo"]["campos"] if c["coluna"] == "XPTO")
            self.assertEqual((xp["tipo"], xp["dimensao"]), ("descricao", "Indicador"))  # correção manual mantida
            self.assertTrue(any("mantida a sua correção" in w for w in s["catalogo"]["avisos"]))
            # gerar o cubo sem nova rodada guarda o que foi digitado
            s = t.aprovar_catalogo(self.pid, sid, {"confirm": True, "complemento": "guardar"})
            self.assertEqual((s["rodadas"][1]["status"], s["rodadas"][1]["complemento"]), ("guardada", "guardar"))
            man = t.criar_cubo(self.pid, sid, {})
            # depois do cubo pronto: outra rodada e o MESMO cubo é reconstruído
            t.complementar(self.pid, sid, {"respostas": [{"pergunta": "Dúvida nova?", "resposta": "sim"}]})
            s = t.receber_resposta(self.pid, sid, {"texto": resposta([], "r3")})
            self.assertEqual((s["catalogo"]["status"], s["catalogo"]["perguntas"], len(s["rodadas"])), ("proposto", [], 2))
            t.aprovar_catalogo(self.pid, sid, {"confirm": True})
            self.assertEqual(t.criar_cubo(self.pid, sid, {})["id"], man["id"])
