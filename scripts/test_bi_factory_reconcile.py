"""Conciliação V2: apenas hashes de arquivos de código, sem escrita em checkout."""
import importlib.util
from pathlib import Path
import tempfile
from unittest.mock import patch
import unittest

F=Path(__file__).with_name("bi_factory_reconcile.py")
spec=importlib.util.spec_from_file_location("bi_factory_reconcile",F)
reconcile=importlib.util.module_from_spec(spec);spec.loader.exec_module(reconcile)

class ReconcileTests(unittest.TestCase):
    def test_three_way_classification(self):
        A,B,C="a"*64,"b"*64,"c"*64
        checks=[
          ((A,A,A),"IGUAL"),
          ((A,B,A),"REMOTO_APENAS"),
          ((A,A,B),"LOCAL_APENAS"),
          ((A,B,C),"CONFLITO_DUAS_PONTAS"),
          ((None,B,None),"REMOTO_NOVO"),
          ((None,B,C),"CONFLITO_NOVOS"),
          ((A,None,A),"REMOTO_REMOVEU"),
          ((A,None,C),"CONFLITO_REMOCAO"),
          ((A,B,B),"IGUAL"),
          ((A,B,"!SYMLINK"),"BLOCK_SYMLINK"),
        ]
        for input,expected in checks:
            with self.subTest(expected=expected):
                self.assertEqual(reconcile.classify(*input),expected)

    def test_filters_never_include_storage_or_secret_data(self):
        allowed=[
            "web/bi_factory/src/main.jsx",
            "web/bi_factory/public/index.html",
            "scripts/bi_knowledge_memory.py",
            "scripts/serve_bi_factory_api.py"]
        forbidden=[
            "storage/working/projects/personal.json",
            ".git/config", "web/bi_factory/node_modules/a.js",
            "scripts/secret.env","README.md","docs/DIARIO_TECNICO.md"]
        self.assertTrue(all(map(reconcile.selected,allowed)))
        self.assertFalse(any(map(reconcile.selected,forbidden)))

    def test_audit_distinguishes_conflict_and_safe_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            b,r,l=(home/x for x in ("base","remote","local"))
            for folder in (b,r,l):folder.mkdir()
            paths=["web/bi_factory/src/main.jsx",
                   "scripts/bi_knowledge_memory.py",
                   "web/bi_factory/src/new.jsx",
                   "scripts/serve_bi_factory_api.py"]
            def write(root,name,value):
                file=root/name;file.parent.mkdir(parents=True,exist_ok=True)
                file.write_text(value)
            write(b,paths[0],"antigo");write(r,paths[0],"remoto");write(l,paths[0],"local")
            write(b,paths[1],"antigo");write(r,paths[1],"atualizado");write(l,paths[1],"antigo")
            write(r,paths[2],"novo")
            write(b,paths[3],"antigo");write(r,paths[3],"antigo");write(l,paths[3],"personalizado")
            with patch.object(reconcile,"tracked",return_value=set(paths)):
                output=reconcile.audit(b,r,l)
            self.assertEqual(output["conflicts"],[paths[0]])
            self.assertEqual(output["safe_candidates"],[paths[2],paths[1]] if paths[2]<paths[1] else [paths[1],paths[2]])
            self.assertEqual(output["local_only"],[paths[3]])
            self.assertFalse(output["ready"])
            summary=reconcile.public_report(output,"1"*40,"2"*40,"teste/cadastro-filtros-20261113")
            self.assertIn("REQUER_REVISAO",summary)
            self.assertIn("nenhuma promocao para 8506",summary)

    def test_three_way_merge_dry_run_does_not_write_local_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            base,remote,local=(home/d for d in ("base","remote","local"))
            for directory in (base,remote,local):directory.mkdir()
            target="web/bi_factory/src/main.jsx"
            old="first\nsecond\nthird\n"
            remote_text="REMOTE-first\nsecond\nthird\n"
            local_text="first\nsecond\nLOCAL-third\n"
            for parent,content in ((base,old),(remote,remote_text),(local,local_text)):
                file=parent/target;file.parent.mkdir(parents=True,exist_ok=True)
                file.write_text(content)
            before=(local/target).read_bytes()
            with patch.object(reconcile,"tracked",return_value={target}):
                summary=reconcile.audit(base,remote,local)
            self.assertEqual(summary["conflicts"],[target])
            simulation=reconcile.simulate_three_way_merges(base,remote,local,summary)
            self.assertEqual(simulation["textual_clean"],[target])
            self.assertEqual(simulation["manual_conflict"],[])
            self.assertEqual((local/target).read_bytes(),before)
            summary["merge_simulation"]=simulation
            report=reconcile.public_report(summary,"1"*40,"2"*40,"teste/cadastro-filtros-20261113")
            self.assertIn("mesclas_textuais_limpas=1",report)
            self.assertNotIn("REMOTE-first",report)

    def test_merge_dry_run_detects_overlapping_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            base,remote,local=(home/d for d in ("base","remote","local"))
            for d in (base,remote,local):d.mkdir()
            name="scripts/bi_knowledge_library.py"
            contents=("a\nSAME\nz\n","a\nREMOTE\nz\n","a\nLOCAL\nz\n")
            for d,value in zip((base,remote,local),contents):
                file=d/name;file.parent.mkdir(parents=True,exist_ok=True)
                file.write_text(value)
            with patch.object(reconcile,"tracked",return_value={name}):
                summary=reconcile.audit(base,remote,local)
            result=reconcile.simulate_three_way_merges(base,remote,local,summary)
            self.assertEqual(result["manual_conflict"],[name])
            self.assertFalse(result["textual_clean"])

    def test_merge_dry_run_blocks_symlink(self):
        with tempfile.TemporaryDirectory() as tmp:
            home=Path(tmp)
            base,remote,local=(home/d for d in ("base","remote","local"))
            for d in (base,remote,local):d.mkdir()
            name="web/bi_factory/src/main.jsx"
            for d in (base,remote):
                file=d/name;file.parent.mkdir(parents=True,exist_ok=True)
                file.write_text("a\n")
            target=home/"secret";target.write_text("secret")
            file=local/name;file.parent.mkdir(parents=True,exist_ok=True)
            file.symlink_to(target)
            with patch.object(reconcile,"tracked",return_value={name}):
                summary=reconcile.audit(base,remote,local)
            simulation=reconcile.simulate_three_way_merges(base,remote,local,summary)
            self.assertEqual(simulation["blocked"],[name])
            self.assertEqual(target.read_text(),"secret")

    def test_symlink_never_read(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/"scripts").mkdir()
            external=root/"private";external.write_text("secret")
            (root/"scripts/serve_bi_factory_api.py").symlink_to(external)
            self.assertEqual(reconcile.digest(root,"scripts/serve_bi_factory_api.py"),"!SYMLINK")

if __name__=="__main__":
    unittest.main(verbosity=2)
