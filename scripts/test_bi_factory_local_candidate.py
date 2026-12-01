"""Testes offline do candidato de código local (nenhum dado real é acessado)."""
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace

FILE=Path(__file__).with_name("bi_factory_local_candidate.py")
spec=importlib.util.spec_from_file_location("bi_factory_local_candidate",FILE)
candidate=importlib.util.module_from_spec(spec)
spec.loader.exec_module(candidate)

class CandidateTests(unittest.TestCase):
    def test_allowlist_blocks_storage_secret_and_dependencies(self):
        valid=["scripts/bi_knowledge_memory.py","web/bi_factory/src/main.jsx",
               "web/bi_factory/index.html","web/bi_factory/public/logo.png",
               "web/bi_factory/package-lock.json","requirements-knowledge.txt"]
        invalid=["storage/private.json",".git/config",
                 "web/bi_factory/.env","web/bi_factory/node_modules/x.js",
                 "web/bi_factory/src/.secret.js",
                 "web/bi_factory/data/export.json",
                 "scripts/private.env","scripts/test/not_allowed.py",
                 "../outside.jsx","web/bi_factory/dist/index.html"]
        self.assertTrue(all(map(candidate.permitted,valid)))
        self.assertFalse(any(map(candidate.permitted,invalid)))

    def test_copies_local_untracked_customizations_without_mutation(self):
        with tempfile.TemporaryDirectory() as temporary:
            home=Path(temporary);root=home/"local";dest=home/"candidate"
            root.mkdir();dest.mkdir()
            a=root/"web/bi_factory/src/main.jsx"
            a.parent.mkdir(parents=True);a.write_text("CUSTOM LOCAL JSX")
            private=root/"web/bi_factory/.env"
            private.write_text("SECRET_TOKEN=NEVER_COPY")
            hidden=root/"web/bi_factory/node_modules/lib.js"
            hidden.parent.mkdir(parents=True);hidden.write_text("NEVER_COPY")
            result=candidate.copy_local(root,dest)
            self.assertEqual(result["copied"],1)
            self.assertEqual((dest/"web/bi_factory/src/main.jsx").read_text(),"CUSTOM LOCAL JSX")
            self.assertEqual(a.read_text(),"CUSTOM LOCAL JSX")
            self.assertFalse((dest/"web/bi_factory/.env").exists())
            self.assertFalse((dest/"web/bi_factory/node_modules/lib.js").exists())

    def test_overlay_adds_exactly_two_new_remote_files(self):
        with tempfile.TemporaryDirectory() as temporary:
            home=Path(temporary)
            local=home/"local";remote=home/"remote";out=home/"candidate"
            for d in (local,remote,out):d.mkdir()
            for name in candidate.ADDITIONS:
                file=remote/name;file.parent.mkdir(parents=True);file.write_text("REMOTE NEW")
            result=candidate.overlay_additions(remote,local,out)
            self.assertEqual(result["new"],list(candidate.ADDITIONS))
            for name in candidate.ADDITIONS:
                self.assertEqual((out/name).read_text(),"REMOTE NEW")
                self.assertFalse((local/name).exists())
            existing=local/candidate.ADDITIONS[0]
            existing.parent.mkdir(parents=True,exist_ok=True)
            existing.write_text("LOCAL OWN")
            second=candidate.overlay_additions(remote,local,out)
            self.assertIn(candidate.ADDITIONS[0],second["already_local"])
            self.assertEqual(existing.read_text(),"LOCAL OWN")

    def test_symlinks_are_blocked(self):
        with tempfile.TemporaryDirectory() as temporary:
            home=Path(temporary);root=home/"local";root.mkdir()
            private=home/"private";private.write_text("SECRET")
            name="scripts/serve_bi_factory_api.py"
            link=root/name;link.parent.mkdir(parents=True);link.symlink_to(private)
            with self.assertRaisesRegex(ValueError,"FORA_DA_RAIZ"):
                candidate.safe_file(root,name)

    def test_report_only_booleans_not_contents(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            main=root/"web/bi_factory/src/main.jsx"
            memory=root/"scripts/bi_knowledge_memory.py"
            api=root/"scripts/serve_bi_factory_api.py"
            for f in (main,memory,api):f.parent.mkdir(parents=True,exist_ok=True)
            main.write_text("SECRET VALUE\nimport FiscalSourcePicker from \"./FiscalSourcePicker\"")
            memory.write_text("import bi_business_semantics")
            api.write_text("\"/api/fiscal-catalog\" \"knowledge-memory\"")
            inv=candidate.integration_inventory(root)
            self.assertTrue(all(inv.values()))
            self.assertNotIn("SECRET",str(inv))

    def test_local_build_uses_sanitized_environment(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            paths=["scripts/serve_bi_factory_api.py",
                   "scripts/bi_knowledge_memory.py",
                   "scripts/bi_business_semantics.py",
                   "web/bi_factory/package-lock.json",
                   "web/bi_factory/package.json",
                   "web/bi_factory/index.html"]
            for name in paths:
                f=root/name;f.parent.mkdir(parents=True,exist_ok=True)
                f.write_text("pass\n" if name.endswith(".py") else "{}")
            log=root/"test.log"
            seen=[]
            def runner(argv,**kwargs):
                seen.append((argv,kwargs.get("env",{})))
                if "build" in argv:
                    f=root/"web/bi_factory/dist/index.html"
                    f.parent.mkdir(parents=True);f.write_text("BUILD OK")
                return SimpleNamespace(returncode=0)
            with patch.dict("os.environ",{"SECRET_KEY":"DONOTEXPOSE","PATH":"/usr/bin"},clear=True):
                with patch.object(candidate.subprocess,"run",side_effect=runner):
                    result=candidate.run_static_checks(root,log)
            self.assertTrue(result["VITE_BUILD"])
            self.assertEqual(len(seen),2)
            self.assertEqual(seen[0][0][:2],["npm","ci"])
            self.assertNotIn("SECRET_KEY",seen[0][1])
            self.assertIn("npm_config_cache",seen[0][1])

if __name__=="__main__":
    unittest.main(verbosity=2)
