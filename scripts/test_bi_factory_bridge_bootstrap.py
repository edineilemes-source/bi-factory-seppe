"""Verificações do bootstrap que preserva checkout ao buscar commit autorizado."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch

PATH=Path(__file__).with_name("bi_factory_bridge_bootstrap.py")
SPEC=importlib.util.spec_from_file_location("bi_factory_bridge_bootstrap",PATH)
bridge=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(bridge)

class BootstrapTests(unittest.TestCase):
    def test_uses_private_ref_and_does_not_depend_on_mutable_fetch_head(self):
        sha="2"*40
        events=[]
        def fake_git(*args):
            events.append(args)
            if args==("remote","get-url","origin"):
                return "https://github.com/edineilemes-source/bi-factory-seppe.git\n"
            if args==("rev-parse","--verify","refs/bi-factory-bridge-v2/bootstrap^{commit}"):
                return sha+"\n"
            if args[0]=="fetch":return ""
            raise AssertionError("unexpected git invocation: "+str(args))
        with patch.object(bridge,"git",side_effect=fake_git):
            result=bridge.authorized_commit()
        self.assertEqual(result,sha)
        self.assertIn(("fetch","--no-tags","origin",
            "+refs/heads/"+bridge.BRANCH+":refs/bi-factory-bridge-v2/bootstrap"),events)
        self.assertFalse(any("FETCH_HEAD" in str(e) for e in events))

    def test_supports_codespace_ssh_origin(self):
        calls=[]
        def run(*args):
            calls.append(args)
            return ("git@github.com:edineilemes-source/bi-factory-seppe.git" if args[0]=="remote"
                    else "a"*40 if args[0]=="rev-parse" else "")
        with patch.object(bridge,"git",side_effect=run):
            self.assertEqual(bridge.authorized_commit(),"a"*40)
        self.assertEqual(len(calls),3)

    def test_unknown_remote_fails_closed_without_fetch(self):
        with patch.object(bridge,"git",return_value="https://github.com/other/clone.git") as git:
            with self.assertRaisesRegex(RuntimeError,"ORIGIN_DO_REPOSITORIO_NAO_AUTORIZADO"):
                bridge.authorized_commit()
            git.assert_called_once()

    def test_invalid_sha_fails_closed(self):
        def run(*args):
            if args[0]=="remote":return "https://github.com/edineilemes-source/bi-factory-seppe"
            if args[0]=="fetch":return ""
            return "not-a-sha"
        with patch.object(bridge,"git",side_effect=run):
            with self.assertRaisesRegex(RuntimeError,"COMMIT_REMOTO_NAO_VERIFICADO"):
                bridge.authorized_commit()

    def test_bootstrap_does_not_touch_checkout_or_services(self):
        source=PATH.read_text(encoding="utf-8")
        for command in ("git checkout","git reset","git merge","git apply","db:push"):
            self.assertNotIn(command,source)
        self.assertIn("refs/bi-factory-bridge-v2/bootstrap",source)
        self.assertIn("stop_previous_bridge(target)",source)

if __name__=="__main__":
    unittest.main(verbosity=2)
