"""Dados novos no mesmo assunto: estrutura, troca por período, histórico, cubo e integrados. Dados sintéticos."""
import json, sys, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
import test_exclusao as _te  # noqa: E402

CAB = "Ano;Mês;Num;UG;Pago\n"
BASE = CAB + "2026;out;1;SA;100\n2026;nov;1;SA;50\n2026;nov;2;SB;30\n2026;dez;3;SA;10\n"
CAMPOS = [("Ano", "Ano", "data", ""), ("Mês", "Mês", "data", ""), ("Num", "Número", "codigo", "Empenho"), ("UG", "UG", "descricao", "Unidade"), ("Pago", "Valor pago", "valor", "")]


def retrato(raiz):
    """Sem o cache de leitura, que pode ser criado a qualquer momento."""
    return {k: v for k, v in _te.retrato(raiz).items() if not k.endswith(".tabela.csv")}


class AtualizarTests(unittest.TestCase):
    setUp = _te.ExclusaoTests.setUp
    ensinar = _te.ExclusaoTests.ensinar
    rodar = _te.ExclusaoTests.rodar

    def total(self, cid, dims=()):
        from core import cube
        man = cube.carregar(self.pid, cid)
        m = next(x["key"] for x in man["measures"] if x["agg"] == "sum")
        r = cube.consultar(self.pid, cid, list(dims), [m, "lancamentos"])["rows"]
        return {tuple(x[d] for d in dims): (x[m], x["lancamentos"]) for x in r} if dims else (r[0][m], r[0]["lancamentos"])

    def subir(self, sid, csv, nome="nova.csv", ciente=False, **op):
        import bi_atualizar as a
        p = a.receber(self.pid, sid, nome, csv.encode())
        if op:
            p = a.previa(self.pid, sid, op)
        return p, a.confirmar(self.pid, sid, {**p["opcoes"], "assinatura": p["assinatura"], "ciente": ciente})

    def fontes(self):
        import bi_knowledge_domains as dom
        return len(dom.load(self.pid)["sources"])

    def test_estrutura_diferente_e_recusada_sem_registrar_nada(self):
        import bi_atualizar as a

        def corpo(_c, raiz):
            _aid, sid, cid = self.ensinar("Pagamento", BASE, CAMPOS)
            antes = retrato(raiz)
            for csv, chave, valor in [("Ano;Mês;Num;UG\n2026;dez;1;SA\n", "faltam", ["Pago"]),
                                      ("Ano;Mês;Num;UG;Pago;Extra\n2026;dez;1;SA;1;x\n", "sobram", ["Extra"]),
                                      ("Ano;Mês;Num;UG;Valor Pago\n2026;dez;1;SA;1\n", "sobram", ["Valor Pago"]),
                                      (CAB + "2026;dez;1;SA;cem reais\n", "ilegiveis", None)]:
                with self.assertRaises(a.EstruturaDiferente) as e:
                    a.receber(self.pid, sid, "x.csv", csv.encode())
                self.assertIn(chave, e.exception.detalhe)
                if valor:
                    self.assertEqual(e.exception.detalhe[chave], valor)
            with self.assertRaisesRegex(ValueError, "data"):
                a.receber(self.pid, sid, "x.csv", (CAB + "??;dez;1;SA;5\n").encode())
            with self.assertRaisesRegex(ValueError, "mesma planilha"):
                a.receber(self.pid, sid, "x.csv", BASE.encode())
            self.assertEqual(retrato(raiz), antes)
            self.assertEqual(self.total(cid), (190, 4))
        self.rodar(corpo)

    def test_troca_por_periodo_historico_e_retorno(self):
        import bi_atualizar as a, bi_teach as t
        from core import cube

        def corpo(_c, raiz):
            _aid, sid, cid = self.ensinar("Pagamento", BASE, CAMPOS)
            cube.aprovar(self.pid, cid, "eu")
            chaves = [d["key"] for d in cube.carregar(self.pid, cid)["dimensions"]]
            # só dezembro (mês inteiro até a data), colunas em outra ordem
            p, r = self.subir(sid, "Pago;UG;Num;Mês;Ano\n10;SA;3;dez;2026\n25;SB;4;dez;2026\n", "dez.csv")
            self.assertEqual((p["opcoes"]["modo"], p["opcoes"]["nivel"], p["mudam"], p["iguais"]), ("periodo", "mes", 1, 2))
            self.assertEqual((p["antes"], p["depois"], p["conferir"]), ([4, 190], [5, 215], []))
            self.assertEqual(self.total(cid), (215, 5))
            man = cube.carregar(self.pid, cid)
            self.assertEqual((man["status"], man["source"]["rows"], [d["key"] for d in man["dimensions"]]), ("aprovado", 5, chaves))
            self.assertEqual([c["tipo"] for c in r["sessao"]["cargas"]], ["inicial", "atualizacao"])
            # planilha completa: substitui tudo o que traz e corrige um mês antigo, sem dobrar
            cheia = CAB + "2026;out;1;SA;90\n2026;nov;1;SA;50\n2026;nov;2;SB;30\n2026;dez;3;SA;10\n2026;dez;4;SB;25\n2027;jan;5;SA;7\n"
            p, r = self.subir(sid, cheia, "cheia.csv")
            self.assertTrue(any("já fechado" in x and "out/2026" in x for x in p["avisos"]), p["avisos"])
            self.assertEqual(self.total(cid), (212, 6))
            s = r["sessao"]
            self.assertEqual(s["cargas"][-1]["camadas"], [s["cargas"][-1]["id"]])  # as antigas não precisam mais ser lidas
            self.assertEqual([o["ativa"] for o in s["origem"]], [False, False, True])
            self.assertEqual(t.listar(self.pid)[0]["fontes"], ["cheia.csv"])
            # período que encolhe exige ciência
            p = a.receber(self.pid, sid, "parcial.csv", (CAB + "2026;dez;9;SA;1\n").encode())
            self.assertTrue(p["conferir"])
            with self.assertRaisesRegex(ValueError, "ciente"):
                a.confirmar(self.pid, sid, {**p["opcoes"], "assinatura": p["assinatura"]})
            with self.assertRaisesRegex(ValueError, "mudou"):
                a.confirmar(self.pid, sid, {**p["opcoes"], "modo": "tudo", "assinatura": p["assinatura"], "ciente": True})
            self.assertEqual(self.total(cid), (212, 6))
            a.confirmar(self.pid, sid, {**p["opcoes"], "assinatura": p["assinatura"], "ciente": True})
            self.assertEqual(self.total(cid), (178, 5))
            # volta à carga anterior e depois à primeira; nada foi apagado
            hist = t.carregar(self.pid, sid)["cargas"]
            a.retornar(self.pid, sid, {"carga": hist[2]["id"], "confirm": True})
            self.assertEqual(self.total(cid), (212, 6))
            a.retornar(self.pid, sid, {"carga": hist[1]["id"], "confirm": True})
            self.assertEqual(self.total(cid), (215, 5))
            r = a.retornar(self.pid, sid, {"carga": "inicial", "confirm": True})
            self.assertEqual(self.total(cid), (190, 4))
            self.assertEqual((len(r["sessao"]["origem"]), self.fontes()), (4, 4))
            with self.assertRaisesRegex(ValueError, "já são"):
                a.retornar(self.pid, sid, {"carga": "inicial", "confirm": True})
            # corrigir a limpeza depois das cargas não volta a empilhar planilhas antigas
            self.subir(sid, cheia, "cheia.csv")
            s = t.carregar(self.pid, sid); s["regras"] = {"linhas_duplicadas": {"acao": "excluir"}}; t._salvar(self.pid, s)
            with self.assertRaisesRegex(ValueError, "limpeza"):
                a.receber(self.pid, sid, "x.csv", BASE.encode())
            novo = t.criar_cubo(self.pid, sid, {})
            self.assertEqual(self.total(novo["id"]), (212, 6))
        self.rodar(corpo)

    def test_dia_mes_sem_data_e_modos(self):
        import bi_atualizar as a

        def corpo(_c, raiz):
            base = "Data;Num;Pago\n01/12/2026;1;10\n10/12/2026;2;20\n15/12/2026;3;30\n;4;5\n;5;5\n"
            _aid, sid, cid = self.ensinar("Diário", base, [("Data", "Data", "data", ""), ("Num", "Número", "codigo", "Empenho"), ("Pago", "Pago", "valor", "")])
            # só os dias novos: troca por dia, o começo do mês fica
            p = a.receber(self.pid, sid, "s.csv", "Data;Num;Pago\n15/12/2026;3;31\n16/12/2026;6;40\n".encode())
            self.assertEqual((p["opcoes"]["nivel"], p["depois"]), ("dia", [6, 111]))
            # mês inteiro: troca o mês, e o lançamento excluído na origem (dia 10) também sai
            p = a.receber(self.pid, sid, "m.csv", "Data;Num;Pago\n01/12/2026;1;10\n15/12/2026;3;30\n16/12/2026;6;40\n".encode())
            self.assertEqual((p["opcoes"]["nivel"], p["depois"]), ("mes", [5, 90]))
            # menos linhas sem data do que havia: não apaga as antigas e pede conferência
            p = a.receber(self.pid, sid, "n.csv", "Data;Num;Pago\n20/12/2026;7;1\n;8;2\n".encode())
            self.assertEqual(p["depois"], [7, 73]); self.assertTrue(any("sem data" in x for x in p["conferir"]))
            p = a.previa(self.pid, sid, {"modo": "tudo"}); self.assertEqual(p["depois"], [2, 3])
            p = a.previa(self.pid, sid, {"modo": "acrescentar"}); self.assertEqual(p["depois"], [7, 73])
            self.assertEqual(self.total(cid), (70, 5))
            # assunto sem data: a planilha nova substitui tudo por padrão
            _aid, sid2, c2 = self.ensinar("Cadastro", "Mat;Sal\n1;100\n2;200\n", [("Mat", "Matrícula", "codigo", "Servidor"), ("Sal", "Salário", "valor", "")])
            p, _r = self.subir(sid2, "Mat;Sal\n1;110\n2;200\n3;50\n")
            self.assertEqual((p["opcoes"]["modo"], p["modos"], self.total(c2)), ("tudo", ["tudo", "acrescentar"], (360, 3)))
        self.rodar(corpo)

    def test_falha_na_conferencia_nao_altera_nada(self):
        import bi_atualizar as a
        from core import cube

        def corpo(_c, raiz):
            _aid, sid, cid = self.ensinar("Pagamento", BASE, CAMPOS)
            cube.aprovar(self.pid, cid, "eu")
            p = a.receber(self.pid, sid, "n.csv", (CAB + "2027;jan;1;SA;5\n").encode())
            antes, real = retrato(raiz), a._planejar

            def errado(*x):
                r = real(*x); r["esperado"] = [r["esperado"][0], r["esperado"][1] + 1]; return r
            with patch.object(a, "_planejar", errado), self.assertRaisesRegex(ValueError, "não batem"):
                a.confirmar(self.pid, sid, {**p["opcoes"], "assinatura": p["assinatura"]})
            self.assertEqual(retrato(raiz), antes)
            self.assertEqual(self.total(cid), (190, 4))
            a.confirmar(self.pid, sid, {**p["opcoes"], "assinatura": p["assinatura"]})  # e depois funciona
            self.assertEqual(self.total(cid), (195, 5))
        self.rodar(corpo)

    def test_integrado_acompanha_e_antigo_fica_marcado(self):
        from core import cube
        from core.cube import builder, integrar

        def corpo(_c, raiz):
            _a, _s, e = self.ensinar("Empenho", "Data;Num;Valor\n01/01/2026;1;500\n02/01/2026;2;50\n", [("Data", "Data do empenho", "data", ""), ("Num", "Número do empenho", "codigo", "Empenho"), ("Valor", "Empenhado", "valor", "")])
            _a, sid, p = self.ensinar("Pagamento", "Dia;Num;Pago\n01/10/2026;1;100\n", [("Dia", "Data do pagamento", "data", ""), ("Num", "Empenho pago", "codigo", "Empenho"), ("Pago", "Pago", "valor", "")])
            sug = integrar.sugerir(self.pid, e, p)
            spec = {"principal": e, "chave": sug["chave_principal"], "tipo_a": "Empenho", "ligados": [{"cubo": p, "chave": sug["ligados"][0]["mapa"], "tipo": "Pagamento"}]}
            novo, velho = (integrar.construir_integrado(self.pid, spec | {"name": n})["id"] for n in ("Novo", "Velho"))
            for c in (novo, velho):
                cube.aprovar(self.pid, c, "eu")
            m = cube.carregar(self.pid, velho); del m["integracao"]["spec"]
            builder._gravar_json(builder.pasta(self.pid, velho) / "manifest.json", m)
            _p, r = self.subir(sid, "Dia;Num;Pago\n01/10/2026;1;100\n01/11/2026;2;40\n")
            res = {x["nome"]: x["ok"] for x in r["integrados"]}
            self.assertEqual(res, {"Novo": True, "Velho": False})
            m = cube.carregar(self.pid, novo)
            self.assertEqual((m["status"], m["id"], m["name"]), ("aprovado", novo, "Novo"))
            conc = {c["medida"]: c["no_cubo"] for c in m["integracao"]["conciliacao"]}
            self.assertIn(140, conc.values()); self.assertIn(550, conc.values())
            por_id = {c["id"]: c for c in cube.listar(self.pid)}
            self.assertEqual(len(por_id), 4)  # nenhum cubo temporário sobrou
            self.assertTrue(por_id[velho]["desatualizado"]); self.assertFalse(por_id[novo]["desatualizado"])
            self.assertEqual(por_id[velho]["status"], "aprovado")
        self.rodar(corpo)

    def test_excluir_e_restaurar_assunto_com_varias_cargas(self):
        import bi_exclusao as x, bi_atualizar as a

        def corpo(_c, raiz):
            _aid, sid, cid = self.ensinar("Pagamento", BASE, CAMPOS)
            self.subir(sid, CAB + "2027;jan;1;SA;5\n")
            plano = x.planejar(self.pid, "assunto", sid)
            self.assertEqual(len(plano["planilhas"]), 2)
            i = x.excluir(self.pid, {"tipo": "assunto", "id": sid, "assinatura": plano["assinatura"], "confirm": True})
            self.assertEqual(self.fontes(), 0)
            x.restaurar(self.pid, i["id"])
            a.retornar(self.pid, sid, {"carga": "inicial", "confirm": True})
            self.assertEqual(self.total(cid), (190, 4))
        self.rodar(corpo)
