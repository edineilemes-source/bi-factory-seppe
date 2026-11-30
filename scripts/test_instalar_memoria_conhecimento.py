"""Testes isolados de segurança do instalador da memória documental."""
import importlib.util
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location(
    "knowledge_memory_installer",ROOT/"scripts"/"instalar_memoria_conhecimento.py")
installer=importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)

class MemoryInstallerTests(unittest.TestCase):
    def test_merge_keeps_customized_local_lines(self):
        old=b"alpha\nbeta\ngamma\n"
        local=b"alpha\nbeta\ncustom\ngamma\n"
        target=b"alpha changed\nbeta\ngamma\n"
        merged=installer.prepare("example",local,old,target)
        self.assertIn(b"alpha changed",merged)
        self.assertIn(b"custom",merged)
        self.assertNotIn(b"<<<<<<<",merged)

    def test_no_overwrite_on_conflicting_customization(self):
        old=b"alpha\nbeta\n"
        local=b"LOCAL\nbeta\n"
        target=b"REMOTE\nbeta\n"
        with self.assertRaisesRegex(RuntimeError,"Conflito"):
            installer.prepare("example",local,old,target)

    def test_idempotence(self):
        old=b"antigo"
        new=b"atual"
        self.assertEqual(installer.prepare("example",old,old,new),new)
        self.assertEqual(installer.prepare("example",new,old,new),new)

    def test_no_data_paths_ever_written_by_installer(self):
        paths=[*installer.UPDATES,*installer.ADDS]
        self.assertFalse(any(p.startswith("storage/") for p in paths))
        self.assertEqual(set(installer.UPDATES),{
            "scripts/serve_bi_factory_api.py",
            "web/bi_factory/src/KnowledgeLibrary.jsx",
            "web/bi_factory/src/ModelKnowledgeContext.jsx",
            "web/bi_factory/src/OfficialKnowledgeSearch.jsx"})
        self.assertIn("scripts/bi_knowledge_memory.py",installer.ADDS)
        script=(ROOT/"scripts"/"instalar_memoria_conhecimento.py").read_text()
        self.assertNotIn('"reset"',script)
        self.assertNotIn('"checkout"',script)

    def test_previous_memory_release_is_recognized(self):
        from unittest.mock import patch
        previous=b"memoria-versao-anterior"
        base=b"codigo-antes-da-memoria"
        latest=b"memoria-com-perguntas"
        with patch.object(installer,"remote",return_value=previous):
            actual=installer.prepare("example",previous,base,latest)
        self.assertEqual(actual,latest)

    def test_surgical_api_patch_preserves_custom_endpoints_and_is_idempotent(self):
        import ast
        original=(
            'import json\n'
            'class Handler:\n'
            '    def _projects_dispatch(self, method):\n'
            '        # Tela de produtos personalizada e rotas de editor preservadas\n'
            '        if self.path=="/api/products/custom":\n'
            '            self._analytics_send({"custom": True})\n'
            '            return True\n'
            '        return False\n'
        ).encode()
        result=installer.prepare_api("scripts/serve_bi_factory_api.py",
                                      original,b"API-base",b"API-remota")
        text=result.decode()
        self.assertIn('BI_MEMORY_COMPAT_HOOK_V1',text)
        self.assertIn('"/api/products/custom"',text)
        self.assertIn('{"custom": True}',text)
        self.assertEqual(result.replace(
            result[result.index(b"        # BI_MEMORY_COMPAT_HOOK_V1"):
                   result.index(b"        if self.path==\"/api/products/custom\":")],
            b""),original)
        self.assertEqual(installer.adapt_api(result),result)
        ast.parse(text)
        for route in ("knowledge-memory","index-knowledge","knowledge-context","ask-knowledge"):
            self.assertIn('"'+route+'"',text)

    def test_api_patch_routes_only_known_paths_and_preserves_existing_logic(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        import json
        original=(
            'import json\n'
            'class Handler:\n'
            '    def _projects_dispatch(self, method):\n'
            '        if self.path.startswith("/api/products"):\n'
            '            self._analytics_send({"legacy": 1})\n'
            '            return True\n'
            '        return False\n'
        ).encode()
        code=installer.adapt_api(original).decode()
        fake=SimpleNamespace(
            memory_status=lambda pid: {"project_id":pid,"indexed_documents":2},
            ask_question=lambda body: {"question":body["question"],"answer":"trecho"},
            index_project=lambda body: {"indexed_documents":3},
            resolve_context=lambda body: {"terms":body["terms"]},
        )
        import sys
        import types
        fake_module=types.ModuleType("bi_knowledge_memory")
        fake_module.memory_status=fake.memory_status
        fake_module.ask_question=fake.ask_question
        fake_module.index_project=fake.index_project
        fake_module.resolve_context=fake.resolve_context
        context={}
        exec(code,context)
        class MockHandler(context["Handler"]):
            def __init__(self,path,body=None):
                from io import BytesIO
                self.path=path
                data=json.dumps(body or {}).encode()
                self.headers={"Content-Length":str(len(data))}
                self.rfile=BytesIO(data)
                self.result=None
            def _analytics_send(self,data,status=200):
                self.result=(status,data)
        with patch.dict(sys.modules,{"bi_knowledge_memory":fake_module}):
            obj=MockHandler("/api/projects/pmcg-financas-publicas/knowledge-memory")
            self.assertTrue(obj._projects_dispatch("GET"))
            self.assertEqual(obj.result[1]["indexed_documents"],2)
            obj=MockHandler("/api/projects/pmcg-financas-publicas/ask-knowledge",
                             {"project_id":"pmcg-financas-publicas","question":"O que é CAPAG?"})
            self.assertTrue(obj._projects_dispatch("POST"))
            self.assertEqual(obj.result[1]["answer"],"trecho")
            obj=MockHandler("/api/projects/pmcg-financas-publicas/index-knowledge",
                             {"project_id":"pmcg-financas-publicas"})
            self.assertTrue(obj._projects_dispatch("POST"))
            self.assertEqual(obj.result[1]["indexed_documents"],3)
            obj=MockHandler("/api/projects/pmcg-financas-publicas/knowledge-context",
                             {"project_id":"pmcg-financas-publicas","terms":["empenho"]})
            self.assertTrue(obj._projects_dispatch("POST"))
            self.assertEqual(obj.result[1]["terms"],["empenho"])
            obj=MockHandler("/api/projects/pmcg-financas-publicas/ask-knowledge",
                             {"project_id":"other","question":"O que é CAPAG?"})
            self.assertTrue(obj._projects_dispatch("POST"))
            self.assertEqual(obj.result[0],400)
            obj=MockHandler("/api/products/custom")
            self.assertTrue(obj._projects_dispatch("GET"))
            self.assertEqual(obj.result[1],{"legacy":1})
            obj=MockHandler("/api/analytics/anything")
            self.assertFalse(obj._projects_dispatch("GET"))

    def test_refuses_unsafe_api_without_changes(self):
        bad=b'class Handler:\n    pass\n'
        with self.assertRaisesRegex(RuntimeError,"preservada"):
            installer.adapt_api(bad)
        self.assertEqual(bad,b'class Handler:\n    pass\n')

    def test_routes_and_ui_use_same_memory_api(self):
        api=(ROOT/"scripts"/"serve_bi_factory_api.py").read_text()
        ui=(ROOT/"web"/"bi_factory"/"src"/"KnowledgeLibrary.jsx").read_text()
        model=(ROOT/"web"/"bi_factory"/"src"/"ModelKnowledgeContext.jsx").read_text()
        for route in ["knowledge-memory","index-knowledge","knowledge-context","ask-knowledge"]:
            self.assertIn('parts[3] == "'+route+'"',api)
        self.assertIn('"/index-knowledge"',ui)
        self.assertIn('"/knowledge-memory"',ui)
        self.assertIn('"/knowledge-context"',model)
        questions=(ROOT/"web"/"bi_factory"/"src"/"KnowledgeQuestions.jsx").read_text()
        official=(ROOT/"web"/"bi_factory"/"src"/"OfficialKnowledgeSearch.jsx").read_text()
        self.assertIn('"/ask-knowledge"',questions)
        self.assertIn("<KnowledgeQuestions projectId={id}/>",official)

if __name__=="__main__":
    unittest.main(verbosity=2)
