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

    def test_fixed_allowed_issue_types(self):
        self.assertEqual(set(agent.TITLES.values()), {"DIAGNOSTICO", "VALIDAR", "ABRIR", "PREVIEW", "CONCILIAR", "CANDIDATO", "INTEGRAR"})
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

    def test_preview_rejects_non_ui_before_any_network_or_git(self):
        request = agent.parse_request(self.body(profile="basic"))
        with patch.object(agent, "verify") as verifier:
            with self.assertRaisesRegex(RuntimeError, "PREVIEW_REQUER_PERFIL_UI"):
                agent.launch_preview(request, 998)
            verifier.assert_not_called()

    def test_preview_requires_synthetic_isolation(self):
        source = PATH.read_text(encoding="utf-8")
        self.assertIn("PREVIEW_PORT = 8520",source)
        self.assertIn("PREVIEW_TTL = 1800",source)
        self.assertIn('server_file = Path(__file__).with_name("preview_server.py")',source)
        self.assertIn('["npm", "ci", "--ignore-scripts", "--no-audit", "--no-fund"]',source)
        self.assertIn('healthy.get("mode") == "synthetic-readonly"',source)
        self.assertIn("PORTA_8520_JA_OCUPADA",source)
        self.assertIn("SEM_PROXY_API_8505",source)

    def test_conciliar_requires_full_profile_before_git(self):
        request = agent.parse_request(self.body(profile="ui"))
        with patch.object(agent, "verify") as verifier:
            with self.assertRaisesRegex(RuntimeError, "CONCILIAR_REQUER_PERFIL_FULL"):
                agent.reconcile_checkout(request, 998)
            verifier.assert_not_called()

    def test_conciliar_uses_ancestor_and_is_readonly(self):
        source=PATH.read_text(encoding="utf-8")
        self.assertIn('["git","merge-base","HEAD",sha]',source)
        self.assertIn('with tempfile.TemporaryDirectory(prefix="bi-bridge-audit-")',source)
        self.assertIn('reconcile.audit(base,remote,ROOT)',source)
        self.assertIn("CONCILIAR_REQUER_PERFIL_FULL",source)

    def test_candidato_requires_ui_profile_before_git(self):
        request = agent.parse_request(self.body(profile="basic"))
        with patch.object(agent, "verify") as verifier:
            with self.assertRaisesRegex(RuntimeError, "CANDIDATO_REQUER_PERFIL_UI"):
                agent.launch_local_candidate(request, 999)
            verifier.assert_not_called()

    def test_candidato_is_local_copy_and_synthetic_preview_only(self):
        source=PATH.read_text(encoding="utf-8")
        self.assertIn("CANDIDATE_PORT = 8521",source)
        self.assertIn("helper.copy_local(ROOT,candidate)",source)
        self.assertIn("helper.overlay_additions(remote,ROOT,candidate)",source)
        self.assertIn("helper.run_static_checks(candidate,log)",source)
        self.assertIn("healthy.get(\"kind\")==\"local-overlay-candidate\"",source)
        self.assertIn("NENHUM_ARQUIVO_LOCAL_MODIFICADO",source)
        self.assertNotIn("git checkout",source)

    def test_integrar_requires_full_profile_and_locked_branch(self):
        request = agent.parse_request(self.body(profile="ui"))
        with patch.object(agent, "verify") as verifier:
            with self.assertRaisesRegex(RuntimeError, "INTEGRAR_REQUER_PERFIL_FULL"):
                agent.integrate_unified(request, 999)
            verifier.assert_not_called()
        request = agent.parse_request(self.body(profile="full"))
        with patch.object(agent, "verify") as verifier:
            with self.assertRaisesRegex(RuntimeError, "INTEGRAR_RAMO_NAO_AUTORIZADO"):
                agent.integrate_unified(request, 999)
            verifier.assert_not_called()

    def test_integrar_import_only_known_integrator(self):
        source=PATH.read_text(encoding="utf-8")
        self.assertIn('with tempfile.TemporaryDirectory(prefix="bi-factory-integration-remote-")',source)
        self.assertIn("return integrator.integrate(ROOT,remote,number,sha,log)",source)
        self.assertIn("INTEGRAR_CHECKOUT_LOCAL_NAO_ESPERADO",source)

    def test_no_git_mutation_commands(self):
        source = PATH.read_text(encoding="utf-8")
        for command in ("git reset", "git checkout", "git apply", "git merge", "db:push"):
            self.assertNotIn(command, source)


if __name__ == "__main__":
    unittest.main()
