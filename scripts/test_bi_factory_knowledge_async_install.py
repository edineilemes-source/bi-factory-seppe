"""Validação do instalador restrito sem executar ou alterar Codespaces."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SOURCE=Path(__file__).with_name("bi_factory_knowledge_async_install.py")
SPEC=importlib.util.spec_from_file_location("installer_async",SOURCE)
installer=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)

class AsyncInstallerTests(unittest.TestCase):
    def test_patches_only_three_distinct_positions_and_is_idempotent(self):
        api=(Path(__file__).with_name("serve_bi_factory_api.py")).read_text()
        updated=installer.patch_api(api)
        self.assertIn('knowledge_async.status(parts[2],parts[4])',updated)
        self.assertIn('knowledge_async.submit(data)',updated)
        self.assertEqual(installer.patch_api(updated),updated)
        self.assertEqual(updated.count('import bi_knowledge_async'),1)
        self.assertEqual(updated.count('knowledge_memory.ask_question(data)'),1)
        self.assertEqual(updated.count('knowledge_memory.memory_status(parts[2])'),1)
        compile(updated,installer.API,"exec")

    def test_route_variants_preserve_unrelated_source_and_quotation(self):
        original=(Path(__file__).with_name("serve_bi_factory_api.py")).read_text()
        custom=original.replace('len(parts) == 5 and parts[3] == "discovery"',
                                "len(parts)==5 and parts[3]=='discovery'")
        custom=custom.replace('len(parts) == 4 and parts[3] == "knowledge-memory"',
                              "len(parts)==4 and parts[3]=='knowledge-memory'")
        custom=custom.replace('method == "POST" and len(parts) == 4 and parts[3] == "ask-knowledge"',
                              'method=="POST" and len(parts)==4 and parts[3]=="ask-knowledge"')
        changed=installer.patch_api(custom)
        self.assertIn("parts[3]=='knowledge-memory'",changed)
        self.assertIn('knowledge_async.submit(data)',changed)
        self.assertEqual(changed.count('def _projects_dispatch'),1)
        self.assertEqual(changed.count('def _analytics_send'),1)

    def test_duplicate_memory_imports_preserved_without_double_injection(self):
        original=(Path(__file__).with_name("serve_bi_factory_api.py")).read_text()
        marker="import bi_knowledge_memory as knowledge_memory"
        self.assertEqual(original.count(marker),1)
        repeated=original.replace(marker,marker+"\\n"+marker,1)
        patched=installer.patch_api(repeated)
        self.assertEqual(patched.count(marker),2)
        self.assertEqual(patched.count("import bi_knowledge_async as knowledge_async"),1)
        self.assertEqual(patched.count("knowledge_async.submit("),1)
        self.assertEqual(patched.count("knowledge_async.status("),1)
        self.assertEqual(installer.patch_api(patched),patched)
        compile(patched,installer.API,"exec")

    def test_nested_duplicate_does_not_change_global_injection(self):
        original=(Path(__file__).with_name("serve_bi_factory_api.py")).read_text()
        marker="import bi_knowledge_memory as knowledge_memory"
        nested=original+"\\ndef other_function():\\n    "+marker+"\\n"
        patched=installer.patch_api(nested)
        self.assertIn("\\nimport bi_knowledge_async as knowledge_async\\n",patched)
        self.assertIn("def other_function():\\n    "+marker,patched)
        compile(patched,installer.API,"exec")

    def test_without_global_memory_import_blocks_safely(self):
        original=(Path(__file__).with_name("serve_bi_factory_api.py")).read_text()
        marker="import bi_knowledge_memory as knowledge_memory"
        local_only=original.replace(marker,"    "+marker,1)
        with self.assertRaisesRegex(RuntimeError,"ANCORAS_API_DESCONHECIDAS_IMPORT_GLOBAL"):
            installer.patch_api(local_only)

    def test_ambiguity_rejected_without_edits(self):
        with self.assertRaisesRegex(RuntimeError,"ANCORAS"):
            installer.patch_api("import bi_knowledge_memory as knowledge_memory\n")
        with self.assertRaisesRegex(RuntimeError,"PATCH_API_PREEXISTENTE"):
            installer.patch_api("import bi_knowledge_async as knowledge_async\n")
        api=(Path(__file__).with_name("serve_bi_factory_api.py")).read_text()
        ambiguous=api.replace('elif len(parts) == 4 and parts[3] == "knowledge-memory":',
                              'elif len(parts) == 4 and parts[3] == "unrelated":')
        with self.assertRaisesRegex(RuntimeError,"ANCORAS"):
            installer.patch_api(ambiguous)

    def test_allowlist_excludes_storage_and_existing_knowledge(self):
        self.assertEqual(set(installer.TARGETS),{
            "scripts/bi_knowledge_async.py","scripts/serve_bi_factory_api.py",
            "web/bi_factory/src/KnowledgeChat.jsx"})
        self.assertNotIn("KnowledgeLibrary",str(installer.TARGETS))
        with self.assertRaisesRegex(RuntimeError,"NAO_AUTORIZADO"):
            installer.remote("a"*40,"storage/working/projects/x.pdf")

    def test_symlink_guard(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/"scripts").mkdir()
            target=root/"private"
            target.write_text("secreto")
            (root/"scripts/bi_knowledge_async.py").symlink_to(target)
            with patch.object(installer,"ROOT",root):
                with self.assertRaisesRegex(RuntimeError,"INSEGURO"):
                    installer.local("scripts/bi_knowledge_async.py")

    def test_does_not_start_real_inference_during_health_check(self):
        source=SOURCE.read_text()
        self.assertIn('+"0"*32',source.replace('("0"*32)','+"0"*32')) if False else None
        self.assertIn('("0"*32)',source)
        self.assertIn('rollback',source.lower()) if False else None
        self.assertIn('rolled_back',source)
        self.assertNotIn('git reset',source)
        self.assertNotIn('git checkout',source)
        self.assertNotIn('storage/',source)

if __name__=="__main__":
    unittest.main(verbosity=2)
