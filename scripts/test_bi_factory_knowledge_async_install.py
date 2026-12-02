"""Validação do instalador restrito sem executar ou alterar Codespaces."""
from pathlib import Path
import importlib.util
import tempfile
import unittest
from unittest.mock import patch

SOURCE=Path(__file__).with_name("bi_factory_knowledge_async_install.py")
SPEC=importlib.util.spec_from_file_location("installer_async",SOURCE)
installer=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)

def source_api():
    return Path(__file__).with_name("serve_bi_factory_api.py").read_text()

class AsyncInstallerTests(unittest.TestCase):
    def test_injects_once_without_changing_old_routes(self):
        original=source_api()
        updated=installer.patch_api(original)
        self.assertIn("knowledge_async.dispatch_request(self, method)",updated)
        self.assertIn("# BI_KNOWLEDGE_ASYNC_DISPATCH_V3",updated)
        self.assertEqual(updated.count("import bi_knowledge_async as knowledge_async"),1)
        self.assertIn("result=knowledge_memory.ask_question(data)",updated)
        self.assertIn("result=knowledge_memory.memory_status(parts[2])",updated)
        self.assertEqual(installer.patch_api(updated),updated)
        compile(updated,installer.API,"exec")

    def test_original_ask_route_not_required(self):
        original=source_api()
        replaced=original.replace(
            'elif method == "POST" and len(parts) == 4 and parts[3] == "ask-knowledge":',
            'elif method == "POST" and len(parts) == 4 and parts[3] == "old-chat":')
        self.assertNotEqual(replaced,original)
        updated=installer.patch_api(replaced)
        self.assertIn('"old-chat"',updated)
        self.assertIn("knowledge_async.dispatch_request(self, method)",updated)
        compile(updated,installer.API,"exec")

    def test_accepts_duplicate_memory_imports_without_removing_them(self):
        original=source_api()
        marker="import bi_knowledge_memory as knowledge_memory"
        self.assertEqual(original.count(marker),1)
        doubled=original.replace(marker,marker+"\n"+marker,1)
        updated=installer.patch_api(doubled)
        self.assertEqual(updated.count(marker),2)
        self.assertEqual(updated.count("import bi_knowledge_async as knowledge_async"),1)
        self.assertEqual(installer.patch_api(updated),updated)

    def test_nested_memory_import_preserved(self):
        original=source_api()
        nested=original+"\ndef local_function():\n    import bi_knowledge_memory as knowledge_memory\n"
        updated=installer.patch_api(nested)
        self.assertIn("def local_function():\n    import bi_knowledge_memory",updated)
        self.assertEqual(updated.count("import bi_knowledge_async as knowledge_async"),1)
        compile(updated,installer.API,"exec")

    def test_missing_import_fails_safely(self):
        original=source_api().replace(
            "import bi_knowledge_memory as knowledge_memory",
            "import bi_knowledge_memory as other_memory",1)
        with self.assertRaisesRegex(RuntimeError,"IMPORT_MEMORIA_GLOBAL_AUSENTE"):
            installer.patch_api(original)

    def test_missing_or_ambiguous_handler_fails_safely(self):
        with self.assertRaisesRegex(RuntimeError,"ESTRUTURA_API_HANDLER_0"):
            installer.patch_api("import bi_knowledge_memory as knowledge_memory\n")
        changed=source_api().replace("class Handler(", "class NotHandler(",1)
        with self.assertRaisesRegex(RuntimeError,"ESTRUTURA_API_HANDLER_0"):
            installer.patch_api(changed)
        repeated=source_api()+"\nclass Handler:\n    pass\n"
        with self.assertRaisesRegex(RuntimeError,"ESTRUTURA_API_HANDLER_2"):
            installer.patch_api(repeated)

    def test_partial_prior_patch_is_rejected(self):
        with self.assertRaisesRegex(RuntimeError,"PATCH_API_PARCIAL"):
            installer.patch_api(source_api()+
                "\nimport bi_knowledge_async as knowledge_async\n")
        with self.assertRaisesRegex(RuntimeError,"PATCH_API_PREEXISTENTE"):
            installer.patch_api("# BI_KNOWLEDGE_ASYNC_DISPATCH_V3\n")

    def test_allowlist_does_not_touch_storage(self):
        self.assertEqual(set(installer.TARGETS),{
            "scripts/bi_knowledge_async.py","scripts/serve_bi_factory_api.py",
            "web/bi_factory/src/KnowledgeChat.jsx"})
        with self.assertRaisesRegex(RuntimeError,"CAMINHO_REMOTO_NAO_AUTORIZADO"):
            installer.remote("a"*40,"storage/working/projects/x.pdf")

    def test_symlink_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            (root/"scripts").mkdir()
            (root/"private.txt").write_text("secret")
            (root/"scripts/bi_knowledge_async.py").symlink_to(root/"private.txt")
            with patch.object(installer,"ROOT",root):
                with self.assertRaisesRegex(RuntimeError,"INSEGURO"):
                    installer.local("scripts/bi_knowledge_async.py")

    def test_health_check_has_no_real_model_call(self):
        code=SOURCE.read_text()
        self.assertIn('("0"*32)',code)
        self.assertIn('"rolled_back"',code)
        self.assertNotIn("git reset",code)
        self.assertNotIn("git checkout",code)
        self.assertNotIn("storage/",code)

if __name__=="__main__":
    unittest.main(verbosity=2)
