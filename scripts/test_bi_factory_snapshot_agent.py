"""Testes offline de segurança do agente BI Bridge V2 (não acessam GitHub/DB)."""
import importlib.util
import json
from pathlib import Path
import unittest
from unittest.mock import patch

PATH = Path(__file__).resolve().with_name("bi_factory_snapshot_agent.py")
SPEC = importlib.util.spec_from_file_location("bi_factory_snapshot_agent", PATH)
agent = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(agent)


class BridgeSafetyTests(unittest.TestCase):
    def body(self, **changes):
        request = {"branch": "feat/conhecimento-busca-multifontes-simples-20261125",
                   "commit": "f" * 40, "profile": "basic"}
        request.update(changes)
        return json.dumps(request)

    def test_accept_valid_request(self):
        for profile in ("basic", "knowledge", "ui", "full"):
            self.assertEqual(agent.parse_request(self.body(profile=profile))["profile"], profile)

    def test_reject_unsafe_payloads(self):
        for payload in (
            self.body(branch="main"), self.body(branch="feat/../../main"),
            self.body(branch="fix//bad"), self.body(profile="shell"),
            self.body(commit="123"), self.body(extra="arbitrary command"),
            self.body(profile=["basic"]), "{}", "invalid-json",
        ):
            with self.subTest(payload=payload):
                with self.assertRaises(ValueError):
                    agent.parse_request(payload)

    def test_only_three_allowed_issue_types(self):
        self.assertEqual(set(agent.TITLES.values()), {"DIAGNOSTICO", "VALIDAR", "ABRIR"})
        self.assertNotIn("APLICAR", agent.TITLES.values())
        self.assertNotIn("MIGRAR", agent.TITLES.values())

    def test_no_snapshot_before_remote_commit_validation(self):
        request = agent.parse_request(self.body())
        with patch.object(agent, "verify", side_effect=RuntimeError("blocked")) as guard:
            with patch.object(agent, "archive_snapshot") as archive:
                with self.assertRaisesRegex(RuntimeError, "blocked"):
                    agent.validate(request, 999)
                guard.assert_called_once()
                archive.assert_not_called()

    def test_no_git_mutation_commands(self):
        source = PATH.read_text(encoding="utf-8")
        for command in ("git reset", "git checkout", "git apply", "git merge", "db:push"):
            self.assertNotIn(command, source)


if __name__ == "__main__":
    unittest.main()
