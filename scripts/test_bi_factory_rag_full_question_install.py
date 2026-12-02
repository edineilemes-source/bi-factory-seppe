"""Teste offline: pergunta original ao Ollama, busca focal e instalação protegida."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from types import ModuleType
from urllib.parse import urlsplit
from urllib.request import Request
import os
import sys

HERE=Path(__file__).parent
spec=importlib.util.spec_from_file_location("question_fix",HERE/"bi_factory_rag_full_question_install.py")
fix=importlib.util.module_from_spec(spec)
spec.loader.exec_module(fix)


def current_source(path):
    return (HERE/path).read_text()


def local_library_simulation():
    source=current_source("bi_knowledge_library.py")
    function_start=source.index("def interpret_for_model")
    original=source[function_start:]
    assert original.count('    snippets=[]')==1
    original=original.replace("    snippets=[]",
                              "    "+fix.LOCAL_PROFILE_MARKER+"\n    snippets=[]",1)
    original=original.replace('for i,item in enumerate(evidence["matches"],1):',
                              'for i,item in enumerate(evidence["matches"][:2],1):',1)
    original=original.replace('item["excerpt"][:800]','item["excerpt"][:320]',1)
    original=original.replace('"num_predict":350,"num_ctx":4096',
                              '"num_predict":220,"num_ctx":1024',1)
    return source[:function_start]+original


class QuestionFixTests(unittest.TestCase):
    def test_memory_preserves_original_question(self):
        source=current_source("bi_knowledge_memory.py")
        candidate=fix.patch_memory(source)
        self.assertIn('"question":question,"search_query":concept',candidate)
        self.assertIn(fix.MARKER,candidate)
        self.assertEqual(candidate.count(fix.MARKER),1)
        compile(candidate,"bi_knowledge_memory.py","exec")
        self.assertEqual(source[:source.index("def ask_question")],
                         candidate[:candidate.index("def ask_question")])
        with self.assertRaisesRegex(RuntimeError,"CORRECAO_JA_APLICADA"):
            fix.patch_memory(candidate)

    def test_library_preserves_installed_small_context(self):
        local=local_library_simulation()
        candidate=fix.patch_library(local)
        self.assertIn('search_query=payload.get("search_query",question)',candidate)
        self.assertIn(fix.MARKER,candidate)
        self.assertIn('"Responda em português somente com base nas fontes.',candidate)
        self.assertEqual(candidate.count(fix.MARKER),1)
        self.assertIn('evidence=query_concepts(pid,search_query,limit=5)',candidate)
        self.assertIn('"num_predict":220,"num_ctx":1024',candidate)
        self.assertIn('evidence["matches"][:2]',candidate)
        self.assertIn('item["excerpt"][:320]',candidate)
        self.assertIn(fix.LOCAL_PROFILE_MARKER,candidate)
        compile(candidate,"bi_knowledge_library.py","exec")
        self.assertEqual(local[:local.index("def interpret_for_model")],
                         candidate[:candidate.index("def interpret_for_model")])
        with self.assertRaisesRegex(RuntimeError,"CORRECAO_JA_APLICADA"):
            fix.patch_library(candidate)

    def test_guard_unrecognized_local_library(self):
        with self.assertRaisesRegex(RuntimeError,"PERFIL_LOCAL_DESCONHECIDO"):
            fix.patch_library(current_source("bi_knowledge_library.py"))
        damaged=local_library_simulation().replace(
            "    evidence=query_concepts(pid,question,limit=5)",
            "    evidence=query_concepts(pid,'outro',limit=5)",1
        )
        with self.assertRaisesRegex(RuntimeError,"ANCORA_LOCAL_DESCONHECIDA"):
            fix.patch_library(damaged)

    def test_all_profiles_compile_and_keep_two_sources_when_expected(self):
        local=local_library_simulation()
        for profile in fix.PROFILES:
            patched=fix.patch_library(local,profile)
            compile(patched,"candidate.py","exec")
            self.assertIn(fix.MARKER,patched)
            self.assertIn('"num_ctx":'+str(profile[3]),patched)
            self.assertIn('evidence["matches"][:'+str(profile[1])+']',patched)
            self.assertIn("item.get('title','')",patched)
        for status,expected in (
            ("IA local indisponível: HTTP Error 500: internal server error","OLLAMA_HTTP500"),
            ("IA local indisponível: timed out","OLLAMA_TIMEOUT"),
            ("IA local indisponível: IA não indicou referências válidas","REFERENCIAS_INVALIDAS")
        ):
            self.assertEqual(fix._status_code(status),expected)

    def test_local_candidate_uses_full_question_and_focused_lookup(self):
        candidate=fix.patch_library(local_library_simulation())
        fake=ModuleType("bi_knowledge_library")
        captured={}
        def query(project,query,limit):
            captured["search_query"]=query
            return {"matches":[
                {"title":"Portaria","page":4,"sha256":"a"*64,
                 "validity_note":"a conferir","excerpt":"Capacidade de pagamento descrita na portaria",
                 "document_id":"a"},
                {"title":"Portaria","page":5,"sha256":"a"*64,
                 "validity_note":"a conferir","excerpt":"Endividamento, poupança corrente e liquidez relativa",
                 "document_id":"a"}
            ]}
        fake.query_concepts=query
        fake.Request=Request
        fake.urlsplit=urlsplit
        fake.json=json
        fake.os=os
        class Response:
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def read(self,n):
                return json.dumps({"response":json.dumps({
                    "explicacao":"A CAPAG examina indicadores de capacidade de pagamento com base no documento.",
                    "referencias":[1,2],"tipo_sugerido":"dimensao",
                    "formula_sugerida":"","lacunas":"fórmula não demonstrada"
                })}).encode()
        def mock_http(req,timeout=100):
            data=json.loads(req.data)
            captured["prompt"]=data["prompt"]
            captured["num_ctx"]=data["options"]["num_ctx"]
            return Response()
        with patch.dict(sys.modules,{"bi_knowledge_library":fake}):
            with patch.dict(os.environ,{"BI_KNOWLEDGE_OLLAMA_MODEL":"qwen3:1.7b",
                  "BI_KNOWLEDGE_OLLAMA_URL":"http://127.0.0.1:11434"}):
                with patch("urllib.request.urlopen",side_effect=mock_http):
                    self.assertEqual(fix.real_candidate_test(candidate),(True,"SINTESE_VALIDA"))
        self.assertEqual(captured["search_query"],"capag")
        self.assertIn(fix.QUESTION,captured["prompt"])
        self.assertEqual(captured["num_ctx"],1024)


if __name__=="__main__":
    unittest.main(verbosity=2)
