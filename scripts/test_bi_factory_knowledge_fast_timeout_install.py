"""Testes sintéticos: desempenho limitado, sem Ollama real ou documentos."""
from __future__ import annotations
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).parent
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,ROOT/path)
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

fast=load("fast","bi_factory_knowledge_fast_timeout_install.py")
profile=load("profile","bi_factory_ollama_rag_repair.py")
question=load("question","bi_factory_rag_full_question_install.py")
warm=load("warm","bi_factory_knowledge_followup_install.py")

def local_installed_library():
    # Em GitHub o arquivo recebeu keep_alive; no Codespaces o perfil
    # foi instalado separadamente, então simulamos a mesma progressão.
    source=(ROOT/"bi_knowledge_library.py").read_text()
    source=source.replace('"keep_alive":"10m",',"",1)
    source=profile.patch_profile(source,profile.PROFILES[0])
    source=question.patch_library(source,question.PROFILES[0])
    source=warm.keep_warm(source)
    return source

def local_installed_memory():
    return question.patch_memory((ROOT/"bi_knowledge_memory.py").read_text())


class FastRepairTests(unittest.TestCase):
    def test_library_limits_runtime_and_preserves_citations(self):
        original=local_installed_library()
        result=fast.patch_library(original)
        self.assertIn(fast.MARKER,result)
        self.assertIn('"num_predict":96,"num_ctx":1024',result)
        self.assertIn('timeout=42',result)
        self.assertIn('"keep_alive":"10m"',result)
        self.assertIn('referencias (lista dos números usados',result)
        self.assertIn('query_concepts(pid,search_query,limit=5)',result)
        self.assertIn('evidence["matches"][:2]',result)
        self.assertIn('BI_FACTORY_OLLAMA_RAG_CTX_ADAPT_V1',result)
        self.assertIn('BI_FACTORY_RAG_FULL_QUESTION_V1',result)
        self.assertEqual(fast.patch_library(result),result)
        compile(result,"bi_knowledge_library.py","exec")
        a,_=fast.fn_range(original,"interpret_for_model")
        self.assertEqual(original[:a],result[:a])

    def test_library_guards_unknown_profile(self):
        source=(ROOT/"bi_knowledge_library.py").read_text()
        with self.assertRaisesRegex(RuntimeError,"PERFIL_COMPACTO_2_AUSENTE"):
            fast.patch_library(source)
        customized=local_installed_library().replace('"num_predict":220',
                                                      '"num_predict":140',1)
        with self.assertRaisesRegex(RuntimeError,"PARAMETROS_MODELO_LOCAL_ALTERADOS"):
            fast.patch_library(customized)

    def test_memory_reports_sanitized_failure(self):
        source=local_installed_memory()
        result=fast.patch_memory(source)
        self.assertIn("BI_FACTORY_OLLAMA_FAST_STATUS_V1",result)
        self.assertIn("Ollama excedeu o limite de 42 segundos",result)
        self.assertIn("generated.get",result)
        compile(result,"bi_knowledge_memory.py","exec")
        self.assertEqual(fast.patch_memory(result),result)

    def test_react_error_and_followup_field_preserved(self):
        source=(ROOT.parent/"web/bi_factory/src/KnowledgeChat.jsx").read_text()
        # O GitHub já inclui a correção do cache; reconstruímos a versão
        # anteriormente instalada no Codespaces para testar o instalador.
        new_cache=('   if(result?.answer_type==="ai_local"||result?.answer_type==="approved_concept"){\n'
                   '    answerCache.current.set(key,result);\n'
                   '    if(answerCache.current.size>20)\n'
                   '     answerCache.current.delete(answerCache.current.keys().next().value);\n'
                   '   }')
        old_cache=('   answerCache.current.set(key,result);\n'
                   '   if(answerCache.current.size>20)\n'
                   '    answerCache.current.delete(answerCache.current.keys().next().value);')
        self.assertIn(new_cache,source)
        source=source.replace(new_cache,old_cache,1)
        source=source.replace(
            'onClick={()=>{setMessages([]);setRequestError("");answerCache.current.clear()}}',
            'onClick={()=>{setMessages([]);setRequestError("")}}',1)
        result=fast.patch_chat(source)
        self.assertIn("BI_FACTORY_OLLAMA_FAST_STATUS_V1",result)
        self.assertIn("msg.result?.message",result)
        self.assertIn('if(result?.answer_type==="ai_local"',result)
        self.assertIn('answerCache.current.clear()}}',result)
        self.assertIn("BI_KNOWLEDGE_FOLLOWUP_V1",result)
        self.assertTrue(result.index('className="knowledgeChatHistory"')<
                        result.index('className="knowledgeChatComposer"'))
        self.assertEqual(fast.patch_chat(result),result)


if __name__=="__main__":
    unittest.main(verbosity=2)
