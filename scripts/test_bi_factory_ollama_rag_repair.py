"""Testes de compatibilidade e isolamento do reparo RAG Ollama.

Nenhum Ollama, PDF ou backend real é acessado durante os testes.
"""
from __future__ import annotations
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

ROOT=Path(__file__).parent
PATH=ROOT/"bi_factory_ollama_rag_repair.py"
SPEC=importlib.util.spec_from_file_location("rag_repair",PATH)
repair=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(repair)


class RagRepairTests(unittest.TestCase):
    def source(self):
        return (ROOT/"bi_knowledge_library.py").read_text()

    def test_profile_changes_only_interpreter(self):
        src=self.source()
        a,b=repair.segment_range(src)
        for name,count,limit,ctx,predict in repair.PROFILES:
            updated=repair.patch_profile(src,(name,count,limit,ctx,predict))
            self.assertEqual(src[:a],updated[:a])
            self.assertIn(repair.MARKER,updated)
            self.assertEqual(updated.count(repair.MARKER),1)
            self.assertIn('enumerate(evidence["matches"][:'+str(count)+'],1)',updated)
            self.assertIn('item["excerpt"][:'+str(limit)+']',updated)
            self.assertIn('"num_predict":'+str(predict)+',"num_ctx":'+str(ctx),updated)
            self.assertEqual(updated.count("def interpret_for_model("),1)
            self.assertIn("Se faltar base, escreva 'não demonstrado nas fontes'",updated)
            compile(updated,str(repair.LIB),"exec")
            with self.assertRaisesRegex(RuntimeError,"PERFIL_ADAPTATIVO_JA_INSTALADO"):
                repair.patch_profile(updated,repair.PROFILES[0])

    def test_local_customization_outside_function_preserved(self):
        src=self.source()
        custom=src.replace("MAX_PAGES=240","MAX_PAGES=139",1)
        modified=repair.patch_profile(custom,repair.PROFILES[0])
        self.assertIn("MAX_PAGES=139",modified)
        self.assertEqual(modified[:modified.index("def interpret_for_model")],
                         custom[:custom.index("def interpret_for_model")])

    def test_unknown_local_function_does_not_patch(self):
        src=self.source()
        bad=src.replace('for i,item in enumerate(evidence["matches"],1):',
                        'for i,item in enumerate(evidence["matches"][:4],1):')
        with self.assertRaisesRegex(RuntimeError,"ANCORA_RAG_LOCAL_NAO_RECONHECIDA"):
            repair.patch_profile(bad,repair.PROFILES[0])

    def test_candidate_requires_actual_text_and_citations(self):
        src=repair.patch_profile(self.source(),repair.PROFILES[0])
        class Lib:
            def __init__(self,refs,exp):
                self.refs=refs
                self.exp=exp
            def query_concepts(self,*args,**kwargs):
                return {"matches":[{"title":"Doc","page":1,"sha256":"0"*64,
                    "validity_note":None,"excerpt":"conteudo","document_id":"a"}]}
        import os
        import json
        from urllib.parse import urlsplit
        from urllib.request import Request
        class R:
            def __init__(self,body):
                self.body=body
            def __enter__(self):return self
            def __exit__(self,*args):return False
            def read(self,n):return self.body
        dummy=Lib([1],"CAPAG é avaliada pelos indicadores presentes na norma.")
        # Monta namespace com os mesmos nomes importados pela biblioteca.
        dummy.query_concepts=dummy.query_concepts
        dummy.os=os
        dummy.json=json
        dummy.Request=Request
        dummy.urlsplit=urlsplit
        def make_urlopen(req,timeout):
            data=json.dumps({"response":json.dumps({
                "explicacao":dummy.exp,
                "tipo_sugerido":"indefinido",
                "formula_sugerida":"",
                "referencias":dummy.refs,
                "lacunas":"não demonstrado nas fontes"})}).encode()
            return R(data)
        # Dentro da função ocorre import local de urllib.request.urlopen.
        with patch("urllib.request.urlopen",side_effect=make_urlopen):
            with patch.dict(os.environ,{
                "BI_KNOWLEDGE_OLLAMA_MODEL":"qwen3:1.7b",
                "BI_KNOWLEDGE_OLLAMA_URL":"http://127.0.0.1:11434"}):
                self.assertTrue(repair.candidate_result(dummy,src))
                dummy.exp=""
                self.assertFalse(repair.candidate_result(dummy,src))
                dummy.exp="CAPAG é avaliada pelos indicadores presentes na norma."
                dummy.refs=[]
                self.assertFalse(repair.candidate_result(dummy,src))


if __name__=="__main__":
    unittest.main(verbosity=2)
