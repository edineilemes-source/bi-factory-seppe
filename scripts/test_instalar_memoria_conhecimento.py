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
