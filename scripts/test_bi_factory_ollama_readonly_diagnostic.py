"""Testes offline do diagnóstico somente leitura; não consulta Ollama real."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

PATH=Path(__file__).with_name("bi_factory_ollama_readonly_diagnostic.py")
SPEC=importlib.util.spec_from_file_location("ollama_readonly_diagnostic",PATH)
diag=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(diag)

class DiagnosticTests(unittest.TestCase):
    def test_reasons_are_generic_without_source_content(self):
        cases={
            "IA local não configurada; trechos documentais disponíveis":"MODELO_NAO_CONFIGURADO",
            "Configuração da IA local não autorizada":"ENDERECO_OLLAMA_NAO_AUTORIZADO",
            "IA local indisponível: timed out":"TIMEOUT_OLLAMA_CPU",
            "IA local indisponível: HTTP Error 500":"OLLAMA_HTTP_500",
            "IA local indisponível: HTTP Error 404":"OLLAMA_HTTP_404",
            "IA local indisponível: HTTP Error 400":"OLLAMA_HTTP_400",
            "IA local indisponível: Expecting value: line 1 column 1 (char 0)":"OLLAMA_JSON_VAZIO_OU_INVALIDO",
            "IA local indisponível: Unterminated string starting at":"OLLAMA_JSON_TRUNCADO_OU_MALFORMADO",
            "IA local indisponível: IA não indicou referências válidas":"OLLAMA_REFERENCIAS_INVALIDAS",
            "IA local indisponível: connection refused":"OLLAMA_CONEXAO_RECUSADA",
            "Rascunho produzido por IA local, sujeito à validação das fontes":"GERACAO_OLLAMA_FUNCIONANDO",
            "Nenhum trecho correspondente nos PDFs já indexados":"SEM_TRECHOS_PARA_PERGUNTA"
        }
        for phrase,expected in cases.items():
            self.assertEqual(diag._classified_reason(phrase),expected)

    def test_api_env_reads_only_ollama_allowlist(self):
        class Proc:
            def __truediv__(self,key):
                return self
            def read_bytes(self):
                return (b"SECRET_DO_NOT_PRINT=topsecret\x00"
                        b"BI_KNOWLEDGE_OLLAMA_MODEL=qwen3:1.7b\x00"
                        b"BI_KNOWLEDGE_OLLAMA_URL=http://127.0.0.1:11434\x00")
        result=diag._api_model(Proc())
        self.assertEqual(result["BI_KNOWLEDGE_OLLAMA_MODEL"],"qwen3:1.7b")
        self.assertEqual(len(result),2)
        self.assertNotIn("topsecret",str(result))

    def test_duplicated_model_var_blocks(self):
        class Proc:
            def __truediv__(self,key):
                return self
            def read_bytes(self):
                return b"BI_KNOWLEDGE_OLLAMA_MODEL=a\x00BI_KNOWLEDGE_OLLAMA_MODEL=b\x00"
        with self.assertRaisesRegex(RuntimeError,"VARIAVEL_DUPLICADA"):
            diag._api_model(Proc())

if __name__=="__main__":
    unittest.main(verbosity=2)
