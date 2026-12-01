"""Testes sem Codespaces: Host Vite autorizado apenas para o próprio Codespace."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SRC = Path(__file__).with_name("bi_factory_repair_browser_8506.py")
SPEC = importlib.util.spec_from_file_location("repair_8506", SRC)
fix = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fix)

VITE = b'import { defineConfig } from "vite";\nexport default defineConfig({plugins:[],server:{host:"0.0.0.0",port:8506}});\n'

class BrowserFixTests(unittest.TestCase):
    def test_codespace_hostname_validated(self):
        self.assertEqual(fix.codespace_host("organic-banana-123"),"organic-banana-123-8506.app.github.dev")
        for name in (None, "", "https://evil", "bad.example", "ABC", "foo/bar", "-bad"):
            self.assertIsNone(fix.codespace_host(name))

    def test_allowedhost_is_specific_not_wildcard(self):
        amended=fix.patched_config(VITE).decode()
        self.assertIn("process.env.CODESPACE_NAME + '-8506.app.github.dev'",amended)
        self.assertNotIn("allowedHosts: true",amended)
        self.assertNotIn("'.app.github.dev'",amended)
        self.assertIn('host:"0.0.0.0"',amended)

    def test_existing_host_customization_is_not_overridden(self):
        with self.assertRaisesRegex(RuntimeError,"JA_CONFIGURADO"):
            fix.patched_config(VITE.replace(b"server:{",b"server:{allowedHosts:['custom.example'],"))
        with self.assertRaisesRegex(RuntimeError,"ESTRUTURA"):
            fix.patched_config(b"module.exports = {}")

    def test_fix_changes_only_vite_config_and_preserves_backup(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/".git").mkdir()
            target=root/"web/bi_factory/vite.config.js"
            target.parent.mkdir(parents=True)
            target.write_bytes(VITE)
            storage=root/"storage/information_products/registry.json"
            storage.parent.mkdir(parents=True)
            storage.write_bytes(b"private-product-record")
            with patch.object(fix,"ROOT",root),patch.object(fix,"VITE_CONFIG",target),\
                 patch.object(fix,"BACKUPS",root/".git/bi-factory-bridge-v2/backups"),\
                 patch.object(fix,"request",side_effect=[(200,""),(200,"")]),\
                 patch.object(fix.time,"sleep",return_value=None):
                result=fix.repair_host("organic-banana-123-8506.app.github.dev")
            self.assertIn("CORRIGIDO",result)
            self.assertEqual(storage.read_bytes(),b"private-product-record")
            self.assertIn(b"allowedHosts",target.read_bytes())
            backups=list((root/".git/bi-factory-bridge-v2/backups").glob("*/vite.config.js"))
            self.assertEqual(len(backups),1)
            self.assertEqual(backups[0].read_bytes(),VITE)

    def test_failed_host_check_rolls_back_original_bytes(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/".git").mkdir()
            target=root/"web/bi_factory/vite.config.js"
            target.parent.mkdir(parents=True)
            target.write_bytes(VITE)
            # Response always forbidden; times are mocked to avoid delay.
            with patch.object(fix,"ROOT",root),patch.object(fix,"VITE_CONFIG",target),\
                 patch.object(fix,"BACKUPS",root/".git/bi-factory-bridge-v2/backups"),\
                 patch.object(fix,"request",return_value=(403,"Blocked request")),\
                 patch.object(fix.time,"sleep",return_value=None):
                with self.assertRaisesRegex(RuntimeError,"VITE_NAO_ACEITOU_HOST"):
                    fix.repair_host("organic-banana-123-8506.app.github.dev")
            self.assertEqual(target.read_bytes(),VITE)

    def test_healthy_external_host_does_not_write(self):
        with patch.object(fix.os.environ,"get",return_value="my-codespace"),\
             patch.object(fix,"request",side_effect=[(200,"index"),(200,"api"),(200,"index"),(200,"module")]),\
             patch.object(fix,"repair_host") as repair:
            self.assertEqual(fix.main(),0)
            repair.assert_not_called()

    def test_non_vite_403_must_not_patch(self):
        with patch.object(fix.os.environ,"get",return_value="my-codespace"),\
             patch.object(fix,"request",side_effect=[(200,"index"),(200,"api"),(403,"permission denied"),(0,"")]),\
             patch.object(fix,"repair_host") as repair:
            self.assertEqual(fix.main(),2)
            repair.assert_not_called()

if __name__=="__main__":
    unittest.main(verbosity=2)
