"""Excluir planilha/assunto/cubo com a cadeia inteira, lixeira e restauração. Dados sintéticos."""
import json, sqlite3, sys, unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts")); sys.path.insert(0, str(ROOT)); sys.path.insert(0, str(ROOT / "tests"))
import test_domain_integration as _tdi  # noqa: E402


def retrato(raiz: Path) -> dict:
    """Conteúdo dos arquivos ativos (fora a lixeira e o banco)."""
    out = {}
    for f in raiz.rglob("*"):
        if f.is_file() and "lixeira" not in f.parts and ".sqlite" not in f.name:
            b = f.read_bytes()
            out[str(f.relative_to(raiz))] = json.loads(b) if f.suffix == ".json" else b
    return out


class ExclusaoTests(unittest.TestCase):
    setUp = _tdi.DomainIntegrationTests.setUp

    def ensinar(self, nome, csv, campos, narrativa="x"):
        import bi_data_intake as intake, bi_teach as t
        a = intake.intake(self.pid, {"project_id": self.pid, "mode": "new", "theme": "Contas", "subject": nome, "filename": nome.lower() + ".csv", "data": csv.encode()})
        s = t.criar(self.pid, {"analysis_ids": [a["analysis_id"]], "nome": nome})
        t.receber_resposta(self.pid, s["id"], {"texto": json.dumps({"assunto": nome, "campos": [
            {"coluna": c, "nome_claro": n, "tipo": k, "dimensao": d} for c, n, k, d in campos]})})
        t.aprovar_catalogo(self.pid, s["id"], {"confirm": True})
        return a["analysis_id"], s["id"], t.criar_cubo(self.pid, s["id"], {})["id"]

    def montar(self):
        from core.cube import integrar
        e = self.ensinar("Empenho", "Data;Num;Valor\n01/01/2022;1;100\n02/01/2022;2;50\n",
                         [("Data", "Data do empenho", "data", ""), ("Num", "Número do empenho", "codigo", "Empenho"), ("Valor", "Empenhado", "valor", "")])
        p = self.ensinar("Pago", "Dia;Num;Total\n01/02/2022;1;30\n",
                         [("Dia", "Data do pagamento", "data", ""), ("Num", "Empenho pago", "codigo", "Empenho"), ("Total", "Pago", "valor", "")])
        s = integrar.sugerir(self.pid, e[2], p[2])
        chave = s["chave_principal"]
        i = integrar.construir_integrado(self.pid, {"principal": e[2], "chave": chave, "tipo_a": "Empenho", "ligados": [
            {"cubo": p[2], "chave": s["ligados"][0]["mapa"], "tipo": "Pagamento"}]})["id"]
        return e, p, i

    def rodar(self, fn):
        import bi_factory_catalog as cat
        import bi_factory_projects as proj
        raiz = Path(self.tmp.name)
        with patch.dict("os.environ", {"BI_FACTORY_CUBE_ROOT": str(proj.DIR)}), patch.object(cat, "REGISTRY", raiz / "produtos.json"):
            fn(cat, raiz)

    def test_assunto_leva_planilha_cubo_integrado_e_dicionario_e_volta(self):
        import bi_exclusao as x, bi_teach as t, bi_knowledge_domains as dom
        from core import cube

        def corpo(cat, raiz):
            e, p, i = self.montar()
            cat.write(cat.REGISTRY, [{"id": "p1", "name": "Painel", "cube_ref": f"{self.pid}/{i}"}])
            antes = retrato(raiz)
            plano = x.planejar(self.pid, "planilha", p[0])
            self.assertEqual([a["id"] for a in plano["assuntos"]], [p[1]])
            self.assertEqual([c["id"] for c in plano["cubos"]], [p[2]]); self.assertEqual([c["id"] for c in plano["integrados"]], [i])
            self.assertEqual([y["nome"] for y in plano["produtos"]], ["Painel"])
            self.assertEqual(retrato(raiz), antes)  # planejar não altera nada
            with self.assertRaises(ValueError):
                x.excluir(self.pid, {"tipo": "planilha", "id": p[0], "assinatura": plano["assinatura"]})
            with self.assertRaises(ValueError):
                x.excluir(self.pid, {"tipo": "planilha", "id": p[0], "assinatura": "velha", "confirm": True})
            r = x.excluir(self.pid, {"tipo": "planilha", "id": p[0], "assinatura": plano["assinatura"], "confirm": True})
            self.assertEqual([c["id"] for c in cube.listar(self.pid)], [e[2]])
            self.assertEqual([s["id"] for s in t.listar(self.pid)], [e[1]])
            reg = dom.load(self.pid)
            self.assertEqual([s["analysis_id"] for s in reg["sources"]], [e[0]]); self.assertNotIn("Pago", {d.get("subject") for d in reg["domains"]})
            mem = t.memoria(self.pid)["campos"]
            self.assertNotIn("total", mem)
            self.assertEqual(mem["num"]["nome_claro"], "Número do empenho")  # volta a valer o que o Empenho ensinou
            self.assertNotIn(p[0], {c["analysis_id"] for c in dom.legacy_candidates(self.pid)})
            self.assertEqual(cube.consultar(self.pid, e[2], [], ["lancamentos"])["rows"][0]["lancamentos"], 2)
            x.restaurar(self.pid, r["id"])
            depois = retrato(raiz)
            self.assertEqual(set(depois), set(antes)); self.assertEqual(x.lixeira(self.pid), [])
            self.assertIn("total", t.memoria(self.pid)["campos"])
            self.assertEqual(len(cube.listar(self.pid)), 3)
        self.rodar(corpo)

    def test_apagar_de_vez_limpa_o_banco_so_da_planilha(self):
        import bi_exclusao as x, bi_factory_analytics_adapter as an

        def corpo(_cat, raiz):
            e, p, _i = self.montar()
            pl = x.planejar(self.pid, "assunto", p[1])
            r = x.excluir(self.pid, {"tipo": "assunto", "id": p[1], "assinatura": pl["assinatura"], "confirm": True})
            with self.assertRaises(ValueError):
                x.apagar(self.pid, r["id"], {})
            x.apagar(self.pid, r["id"], {"confirm": True})
            self.assertFalse((an.RAW_DIRECTORY / p[0]).exists()); self.assertEqual(x.lixeira(self.pid), [])
            con = sqlite3.connect(an.DATABASE)
            ids = {r[0] for r in con.execute("SELECT analysis_id FROM analyses")}; con.close()
            self.assertIn(e[0], ids); self.assertNotIn(p[0], ids)
            self.assertFalse([f for f in raiz.rglob("*") if p[2] in f.name or p[1] in f.name])
        self.rodar(corpo)

    def test_so_o_cubo_e_manter_cubo_e_dicionario(self):
        import bi_exclusao as x, bi_teach as t
        from core import cube

        def corpo(_cat, _raiz):
            e, p, i = self.montar()
            pl = x.planejar(self.pid, "cubo", i)
            self.assertEqual((len(pl["cubos"]), pl["integrados"], pl["planilhas"]), (1, [], []))
            x.excluir(self.pid, {"tipo": "cubo", "id": i, "assinatura": pl["assinatura"], "confirm": True})
            self.assertEqual(len(t.listar(self.pid)), 2)
            pl = x.planejar(self.pid, "cubo", e[2])
            r = x.excluir(self.pid, {"tipo": "cubo", "id": e[2], "assinatura": pl["assinatura"], "confirm": True})
            self.assertNotIn("cubo", t.carregar(self.pid, e[1]))
            x.restaurar(self.pid, r["id"]); self.assertEqual(t.carregar(self.pid, e[1])["cubo"]["id"], e[2])
            pl = x.planejar(self.pid, "assunto", p[1])
            x.excluir(self.pid, {"tipo": "assunto", "id": p[1], "assinatura": pl["assinatura"], "confirm": True, "cubos": False, "dicionario": False})
            self.assertIn(p[2], {c["id"] for c in cube.listar(self.pid)}); self.assertIn("total", t.memoria(self.pid)["campos"])
        self.rodar(corpo)

    def test_planilha_de_outro_assunto_fica_e_falha_nao_deixa_metade(self):
        import bi_exclusao as x, bi_teach as t

        def corpo(_cat, raiz):
            e, _p, _i = self.montar()
            outro = t.criar(self.pid, {"analysis_ids": [e[0]], "nome": "Empenho 2"})
            pl = x.planejar(self.pid, "assunto", outro["id"])
            self.assertEqual(pl["planilhas"], []); self.assertEqual(len(pl["planilhas_mantidas"]), 1)
            pl = x.planejar(self.pid, "assunto", e[1])
            antes = retrato(raiz)
            real, n = x.shutil.move, []

            def falha(a, b):
                n.append(1)
                if len(n) == 2:
                    raise OSError("disco")
                return real(a, b)
            with patch.object(x.shutil, "move", falha), self.assertRaises(OSError):
                x.excluir(self.pid, {"tipo": "assunto", "id": e[1], "assinatura": pl["assinatura"], "confirm": True})
            self.assertEqual(retrato(raiz), antes); self.assertEqual(x.lixeira(self.pid), [])
        self.rodar(corpo)


if __name__ == "__main__":
    unittest.main()
