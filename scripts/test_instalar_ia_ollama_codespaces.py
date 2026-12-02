"""Static safety/regression checks; NEVER downloads or starts Ollama in CI."""
from pathlib import Path
import subprocess
import unittest

ROOT=Path(__file__).resolve().parents[1]
FILE=ROOT/"scripts"/"instalar_ia_ollama_codespaces.sh"
SOURCE=FILE.read_text()

class OllamaInstallTests(unittest.TestCase):
    def test_bash_syntax(self):
        subprocess.run(["bash","-n",str(FILE)],check=True,capture_output=True)

    def test_official_localhost_and_small_model_only(self):
        self.assertIn("https://ollama.com/install.sh",SOURCE)
        self.assertIn("MODEL=qwen3:1.7b",SOURCE)
        self.assertIn("OLLAMA_URL=http://127.0.0.1:11434",SOURCE)
        self.assertIn("OLLAMA_HOST=127.0.0.1:11434",SOURCE)
        self.assertNotIn("OLLAMA_HOST=0.0.0.0",SOURCE)
        self.assertNotIn("11434:11434",SOURCE)
        self.assertIn("BI_KNOWLEDGE_OLLAMA_MODEL",SOURCE)
        self.assertIn('bash -n "$STARTER"',SOURCE)

    def test_zstd_is_installed_noninteractively_before_ollama(self):
        self.assertIn("if ! command -v zstd >/dev/null 2>&1; then",SOURCE)
        self.assertIn("command -v apt-get",SOURCE)
        self.assertIn("sudo -n true",SOURCE)
        self.assertIn("DEBIAN_FRONTEND=noninteractive",SOURCE)
        self.assertIn("apt-get update -qq",SOURCE)
        self.assertIn("apt-get install -y --no-install-recommends zstd",SOURCE)
        self.assertIn("command -v zstd >/dev/null 2>&1 || fail",SOURCE)
        self.assertLess(SOURCE.index("apt-get install -y --no-install-recommends zstd"),
                        SOURCE.index('sh "$TEMP/install.sh"'))
        self.assertIn("Dependência zstd já está disponível.",SOURCE)
    def test_broken_yarn_repository_isolated_without_disabling_gpg(self):
        self.assertIn("install_zstd_without_broken_yarn()", SOURCE)
        self.assertIn("dl.yarnpkg.com/debian", SOURCE)
        self.assertIn("sources.list.d", SOURCE)
        self.assertIn("Dir::Etc::sourcelist=/dev/null", SOURCE)
        self.assertIn("Dir::Etc::sourceparts=$isolated_sources", SOURCE)
        self.assertIn("apt-get \"${options[@]}\" update -qq", SOURCE)
        self.assertIn("apt-get \"${options[@]}\" install -y --no-install-recommends zstd", SOURCE)
        self.assertIn("trap 'rm -rf -- \"$isolated_sources\"' EXIT", SOURCE)
        self.assertNotIn("Acquire::AllowInsecureRepositories", SOURCE)
        self.assertNotIn("--allow-unauthenticated", SOURCE)
        self.assertNotIn("trusted=yes", SOURCE)
        self.assertNotIn("apt-key add", SOURCE)

    def test_non_destructive_api_restart_and_persistence(self):
        self.assertIn("serve_bi_factory_api.py",SOURCE)
        self.assertIn("(p/\"cwd\").resolve()!=root",SOURCE)
        self.assertIn("len(pids)==1",SOURCE)
        self.assertIn("BI_FACTORY_OLLAMA_AUTOSTART_V1",SOURCE)
        self.assertIn('.git/bi-factory-ollama.env',SOURCE)
        self.assertIn("cp -p",SOURCE)
        self.assertNotIn('git reset',SOURCE)
        self.assertNotIn('git checkout',SOURCE)
        self.assertNotIn('rm -rf "$ROOT"',SOURCE)
        self.assertNotIn("git push",SOURCE)
        self.assertIn('PDFs já indexados',SOURCE)

    def test_library_patch_has_backup_and_syntax_guard(self):
        self.assertIn('cp -p "$LIBRARY" "$BACKUP/bi_knowledge_library.py"',SOURCE)
        self.assertIn('compile(data,str(p),"exec")',SOURCE)
        self.assertIn('old_timeout="with urlopen(request,timeout=20) as response:"',SOURCE)

if __name__=="__main__":
    unittest.main(verbosity=2)
