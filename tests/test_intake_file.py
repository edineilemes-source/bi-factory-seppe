"""Envio binário de planilha (Ensinar o assunto → novo assunto): sem base64, até 80 MB,
mensagem clara quando passa do limite e o corpo é sempre lido (sem conexão cortada)."""
import io, json, sys, unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_domain_integration as _tdi  # noqa: E402
import test_teach_flow as _ttf  # noqa: E402


class _Handler:
    def __init__(self, path, body, length=None):
        self.path = path
        self.headers = {"Content-Length": str(len(body) if length is None else length)}
        self.rfile = io.BytesIO(body)
        self.wfile = io.BytesIO()
        self.status = None

    def send_response(self, code): self.status = code
    def send_header(self, *_): pass
    def end_headers(self): pass


class IntakeFileTests(unittest.TestCase):
    setUp = _tdi.DomainIntegrationTests.setUp

    def _post(self, body, length=None, assunto="Liquidação"):
        import bi_knowledge_domains as d
        h = _Handler(f"/api/projects/{self.pid}/domains/intake-file?filename=liq.xlsx&mode=new"
                     f"&theme={quote('Prestação de contas')}&subject={quote(assunto)}", body, length)
        self.assertTrue(d.dispatch(h, "POST"))
        return h.status, json.loads(h.wfile.getvalue()), h

    def test_novo_assunto_por_envio_binario(self):
        st, r, _ = self._post(_ttf.planilha())
        self.assertEqual(st, 200, r)
        self.assertEqual(r["intake"]["domain"]["subject"], "Liquidação")
        self.assertEqual(r["intake"]["domain"]["theme"], "Prestação de contas")
        # o mesmo nome de assunto reaproveita o assunto; outro nome cria outro
        _, r2, _ = self._post(_ttf.planilha())
        self.assertEqual(r2["intake"]["domain"]["id"], r["intake"]["domain"]["id"])
        _, r3, _ = self._post(_ttf.planilha(), assunto="Pagamento")
        self.assertNotEqual(r3["intake"]["domain"]["id"], r["intake"]["domain"]["id"])

    def test_acima_do_limite_responde_mensagem_e_le_o_corpo(self):
        import bi_factory_analytics_adapter as a
        with patch.object(a, "MAX_RAW_FILE_BYTES", 1000):
            st, r, h = self._post(b"x" * 5000)
        self.assertEqual(st, 400)
        self.assertIn("limite", r["error"])
        self.assertEqual(h.rfile.read(), b"")  # corpo consumido: o navegador recebe a resposta

    def test_vazio(self):
        st, r, _ = self._post(b"")
        self.assertEqual(st, 400)


if __name__ == "__main__":
    unittest.main()
