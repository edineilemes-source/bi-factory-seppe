"""Regressões do diagnóstico somente-leitura, sem Codespaces nem Ollama."""
import importlib.util
import io
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch
import unittest

MODULE=Path(__file__).with_name("diagnosticar_ia_codespaces.py")
spec=importlib.util.spec_from_file_location("diagnostico_ia",MODULE)
diag=importlib.util.module_from_spec(spec)
spec.loader.exec_module(diag)

class DiagnosticsTests(unittest.TestCase):
    def test_addresses_remain_private_and_local(self):
        self.assertTrue(diag.safe_ollama_address("http://127.0.0.1:11434"))
        self.assertTrue(diag.safe_ollama_address("http://localhost:11434"))
        for value in ["https://127.0.0.1:11434","http://evil.com:11434",
                      "http://127.0.0.1:11435","http://127.0.0.1:11434/?x=1",
                      "http://user:pass@127.0.0.1:11434"]:
            self.assertFalse(diag.safe_ollama_address(value),value)

    def test_unconfigured_model_does_not_claim_success(self):
        with patch.object(diag,"query",return_value={"_error":"sem servidor"}),\
             patch.object(diag,"backend_process_environments",return_value=[]),\
             patch.object(diag.shutil,"which",return_value=None),\
             patch.dict("os.environ",{},clear=True):
            result=diag.probe()
        self.assertFalse(result["model_installed"])
        self.assertFalse(result["process_verified"])
        self.assertEqual(result["configured_model"],"")
        output=io.StringIO()
        with redirect_stdout(output):
            diag.report(result)
        self.assertIn("NÃO CONFIGURADO",output.getvalue())
        self.assertIn("Nenhum PDF, dado ou configuração foi alterado.",output.getvalue())

    def test_endpoint_and_real_generation_verified(self):
        called=[]
        def fake_query(url,body=None,timeout=4):
            called.append((url,body))
            if url.endswith("/knowledge-memory"):
                return {"project_id":diag.PROJECT,"indexed_documents":2,
                        "pending_documents":0}
            if url.endswith("/api/tags"):
                return {"models":[{"name":"qwen3:latest"}]}
            if url.endswith("/api/generate"):
                return {"response":'{"status":"OK","teste":"funcionando"}'}
            if url.endswith("/interpret"):
                return {"ai_enabled":True,"status":"Rascunho da IA",
                        "interpretation":{"explicacao":"texto com fonte"},
                        "evidence":[{"page":1}]}
            raise AssertionError(url)
        with patch.object(diag,"query",side_effect=fake_query),\
             patch.object(diag,"backend_process_environments",return_value=[
                 {"pid":123,"variables":{"BI_KNOWLEDGE_OLLAMA_MODEL":"qwen3:latest"},
                  "readable":True}]),\
             patch.object(diag.shutil,"which",return_value="/bin/ollama"):
            status=diag.probe()
        output=io.StringIO()
        with redirect_stdout(output):
            diag.report(status)
        self.assertIn("CONFIRMADO: modelo e integração com os PDFs",output.getvalue())
        self.assertTrue(any(u.endswith("/api/generate") for u,_ in called))
        self.assertTrue(any(u.endswith("/interpret") for u,_ in called))

    def test_ollama_available_without_process_config_is_partial(self):
        def fake_query(url,body=None,timeout=4):
            if url.endswith("/knowledge-memory"):
                return {"_error":"HTTP 404"}
            if url.endswith("/api/tags"):
                return {"models":[{"name":"tiny:latest"}]}
            if url.endswith("/api/generate"):
                return {"response":'{"status":"OK","teste":"funcionando"}'}
            raise AssertionError(url)
        with patch.object(diag,"query",side_effect=fake_query),\
             patch.object(diag,"backend_process_environments",return_value=[]),\
             patch.dict("os.environ",{"BI_KNOWLEDGE_OLLAMA_MODEL":"tiny:latest"},clear=True):
            status=diag.probe()
        output=io.StringIO()
        with redirect_stdout(output):
            diag.report(status)
        self.assertIn("PARCIAL",output.getvalue())
        self.assertIn("não prova configuração da API",output.getvalue())

if __name__=="__main__":
    unittest.main(verbosity=2)
