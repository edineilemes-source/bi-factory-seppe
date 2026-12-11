"""Ensure BI Factory preview updates never erase local edits or ignored data."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch,call
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import update_preview_8516 as preview

class TestPreviewUpdate(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.git("init","-q")
        self.git("config","user.name","Test")
        self.git("config","user.email","test@example.invalid")
        self.write("a.py","old\n")
        self.write("b.py","unchanged\n")
        self.write(".gitignore","storage/\n")
        self.git("add",".")
        self.git("commit","-qm","base")
        self.base=self.git("rev-parse","HEAD")
        self.write("a.py","new\n")
        self.write("new.py","new file\n")
        self.git("add",".")
        self.git("commit","-qm","release")
        self.target=self.git("rev-parse","HEAD")
        self.git("checkout","--detach",self.base)
    def tearDown(self):self.tmp.cleanup()
    def git(self,*args):return subprocess.check_output(["git",*args],cwd=self.root,text=True).strip()
    def write(self,name,content):
        path=self.root/name
        path.parent.mkdir(exist_ok=True,parents=True)
        path.write_text(content)
    def test_safe_local_changes_and_storage(self):
        self.write("b.py","custom\n")
        self.write("storage/private.txt","private\n")
        changed,local=preview.preflight_changes(self.root,self.target)
        self.assertEqual(local,{"b.py"})
        self.assertEqual(set(changed),{"a.py","new.py"})
        self.git("merge","--ff-only","--no-overwrite-ignore",self.target)
        self.assertEqual((self.root/"a.py").read_text(),"new\n")
        self.assertEqual((self.root/"b.py").read_text(),"custom\n")
        self.assertEqual((self.root/"storage/private.txt").read_text(),"private\n")
    def test_overlap_refused(self):
        self.write("a.py","local\n")
        with self.assertRaises(RuntimeError):preview.preflight_changes(self.root,self.target)
        self.assertEqual(self.git("rev-parse","HEAD"),self.base)
        self.assertEqual((self.root/"a.py").read_text(),"local\n")
    def test_untracked_collision_refused(self):
        self.write("new.py","local\n")
        with self.assertRaises(RuntimeError):preview.preflight_changes(self.root,self.target)
    def test_staged_only_overlap(self):
        self.write("a.py","staged\n")
        self.git("add","a.py")
        self.write("a.py","old\n")
        with self.assertRaises(RuntimeError):preview.preflight_changes(self.root,self.target)

    def test_reserved_ports_only(self):
        self.assertEqual(preview.PORTS,(8509,8510))
        with patch.object(preview,"owners",return_value=set()) as owners, patch.object(preview.os,"kill") as kill:
            preview.stop_preview(self.root)
            self.assertEqual(owners.call_args_list,[call(8509),call(8510),call(8509),call(8510)])
            kill.assert_not_called()

    def test_foreign_process_never_stopped(self):
        def owners(port):
            self.assertIn(port,(8509,8510))
            return {1234} if port==8509 else set()
        with patch.object(preview,"owners",side_effect=owners), patch.object(preview,"check_process",side_effect=RuntimeError("Processo de outra instalação")), patch.object(preview.os,"kill") as kill:
            with self.assertRaisesRegex(RuntimeError,"outra instalação"):preview.stop_preview(self.root)
            kill.assert_not_called()
