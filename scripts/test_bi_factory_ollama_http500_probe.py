"""Casos determinísticos da sonda HTTP 500, nenhum servidor ou PDF real."""
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

FILE=Path(__file__).with_name("bi_factory_ollama_http500_probe.py")
spec=importlib.util.spec_from_file_location("ollama_probe",FILE)
probe=importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


class ProbeTests(unittest.TestCase):
    def test_reasons_sanitized(self):
        cases={
            'model requires more system memory (9.7 GiB) than is available (8.1 GiB)':"MEMORIA_INSUFICIENTE",
            "model runner has unexpectedly stopped":"PROCESSO_DO_MODELO_ENCERROU",
            "model runner terminated unexpectedly":"PROCESSO_DO_MODELO_ENCERROU",
            "failed to allocate tensor":"MEMORIA_INSUFICIENTE",
            "HTTP 500 Internal Server Error":"ERRO_INTERNO_SEM_CAUSA_EXPLICITA",
            "invalid option foo":"PARAMETRO_NAO_SUPORTADO",
            "a name or document excerpt":"NAO_IDENTIFICADO",
        }
        for value,want in cases.items():
            self.assertEqual(probe.classify(value),want)

    def test_http500_body_classified_but_not_printed(self):
        body=b'{"error":"model requires more system memory (9 GiB) than is available (2 GiB)"}'
        error=HTTPError("http://127.0.0.1:11434/api/generate",500,"Error",{},io.BytesIO(body))
        with patch.object(probe,"urlopen",side_effect=error):
            self.assertEqual(probe.short_probe(),("HTTP_500","MEMORIA_INSUFICIENTE"))

    def test_small_json_succeeds(self):
        class Reply:
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def read(self,n):return json.dumps({"response":json.dumps({"ok":True})}).encode()
        with patch.object(probe,"urlopen",return_value=Reply()) as req:
            self.assertEqual(probe.short_probe(),("SUCESSO","OK"))
            payload=json.loads(req.call_args[0][0].data)
            self.assertEqual(payload["model"],"qwen3:1.7b")
            self.assertEqual(payload["options"]["num_ctx"],1024)
            self.assertNotIn("capag",str(payload).lower())
            self.assertNotIn("https",req.call_args[0][0].full_url)

    def test_log_only_generic_category(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"ollama.log"
            p.write_text("2026-12-02 model runner unexpectedly stopped secret prompt")
            with patch.object(probe,"LOG",p):
                self.assertEqual(probe.log_reason(),"PROCESSO_DO_MODELO_ENCERROU")
        with patch.object(probe,"LOG",Path("/definitely-not-there.log")):
            self.assertEqual(probe.log_reason(),"LOG_INDISPONIVEL")


if __name__=="__main__":
    unittest.main(verbosity=2)
