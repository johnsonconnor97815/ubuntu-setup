import io
import json
import os
import stat
import subprocess
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
import unittest

from ubuntu_setup.cli import main


ROOT = Path(__file__).resolve().parents[1]
PROJECT_SKILLS = (
    "ubuntu-inspect",
    "ubuntu-install",
    "ubuntu-update-review",
    "zsh-setup",
    "claude-extensions",
    "agent-evidence-setup",
    "pi-reset",
)


class AgentInterfaceTests(unittest.TestCase):
    def test_capabilities_expose_the_host_contract(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(["capabilities", "--format", "json"])

        self.assertEqual(code, 0)
        result = json.loads(out.getvalue())
        interface = result["agent_interface"]
        self.assertEqual(interface["schema_version"], 1)
        self.assertEqual(interface["working_directory"], "ubuntu-setup 仓库根目录")
        self.assertIn("--no-open", interface["commands"]["inspect"])
        self.assertIn("--online", interface["commands"]["inspect_online"])
        self.assertIn("unknown 是有效结果", "".join(interface["result_policy"]))
        self.assertIn("只读", interface["authorization"])

    def test_generic_skill_describes_the_shared_entry(self):
        skill = (ROOT / "skills/ubuntu-inspect/SKILL.md").read_text()

        self.assertIn("name: ubuntu-inspect", skill)
        self.assertIn("./ubuntu-setup runtime status --format json", skill)
        self.assertIn("./ubuntu-setup capabilities --format json", skill)
        self.assertIn("./ubuntu-setup inspect --format json --no-open", skill)
        self.assertIn("Exit code `2`", skill)
        self.assertIn("`unknown` means information is missing", skill)

    def test_project_skill_entries_reference_repository_sources(self):
        for name in PROJECT_SKILLS:
            for host in (".agents", ".claude"):
                with self.subTest(skill=name, host=host):
                    source = ROOT / "skills" / name
                    entry = ROOT / host / "skills" / name
                    self.assertTrue((source / "SKILL.md").is_file())
                    self.assertTrue(entry.is_symlink())
                    self.assertEqual(os.readlink(entry), f"../../skills/{name}")
                    self.assertEqual(entry.resolve(), source)

    @staticmethod
    def _snapshot(home):
        snapshot = {}
        for path in home.rglob("*"):
            metadata = path.lstat()
            if path.is_symlink():
                content = os.readlink(path)
            elif path.is_file():
                content = path.read_bytes()
            else:
                content = None
            snapshot[str(path.relative_to(home))] = (
                stat.S_IMODE(metadata.st_mode),
                metadata.st_mtime_ns,
                content,
            )
        return snapshot

    @staticmethod
    def _existing_user_files(home):
        files = {
            ".claude/skills/ubuntu-inspect/SKILL.md": "My custom inspection skill\n",
            ".claude/skills/ubuntu-inspect/notes.txt": "Keep my notes\n",
            ".claude/settings.json": '{"custom": true}\n',
            ".agents/skills/ubuntu-install/SKILL.md": "My Codex installation skill\n",
            ".codex/skills/zsh-setup/SKILL.md": "My shell skill\n",
            ".codex/prompts/ubuntu-install.md": "My existing prompt\n",
        }
        for relative, content in files.items():
            path = home / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
            path.chmod(0o640)
        (home / ".claude/skills/custom").symlink_to("ubuntu-inspect", target_is_directory=True)

    def test_bootstrap_flows_preserve_user_skills_on_repeated_runs(self):
        headless = [
            "passwordless-sudo", "swkit", "claude install", "codex install",
            "verify claude", "verify codex",
        ]
        scenarios = (
            ("no-terminal", (), False, False, headless),
            ("explicit-headless", ("--headless",), True, False, headless),
            ("legacy-flag", ("--skip-skills",), True, False, headless),
            (
                "selected-installs", ("--only", "codex", "--method", "npm", "--with-node"),
                False, False,
                ["passwordless-sudo", "swkit", "codex install --method npm", "node install",
                 "verify codex", "verify node"],
            ),
            ("tui", (), True, False, ["swkit", "tui"]),
            ("forced-tui", ("--skip-skills", "--tui"), True, False, ["swkit", "tui"]),
            ("sudo-headless", ("--headless",), False, True, headless),
            ("sudo-tui", (), True, True, ["swkit", "tui"]),
        )
        # Exercise the real main/headless routing. Only unrelated system, install and UI
        # operations are replaced; any skill writes still run and change the snapshots.
        harness = r'''
source ./bootstrap.sh
record() { printf '%s\n' "$*" >> "$BOOTSTRAP_TEST_CALLS"; }
have_tty() { [[ "$BOOTSTRAP_TEST_TTY" == 1 ]]; }
running_as_sudo_wrapper() { [[ "$BOOTSTRAP_TEST_SUDO" == 1 ]]; }
getent() {
  [[ "$*" == 'passwd bootstrap-test-user' ]] || return 99
  printf 'bootstrap-test-user:x:1000:1000::%s:/bin/bash\n' "$BOOTSTRAP_TEST_SUDO_HOME"
}
kit_scripts_dir() { printf '%s\n' "$BOOTSTRAP_TEST_SCRIPTS"; }
install_swkit_path() { record swkit; }
configure_passwordless_sudo() { record passwordless-sudo; }
verify_cli() { record "verify $1"; }
run_tui() { record tui; }
# A regression must never reach a privileged system operation in this test.
sudo() { record unexpected-sudo; return 99; }
chown() { record unexpected-chown; return 99; }
main "$@"
'''
        for name, args, terminal, sudo_wrapper, expected in scenarios:
            for existing in (False, True):
                with self.subTest(flow=name, existing_user_files=existing):
                    with tempfile.TemporaryDirectory() as directory:
                        temporary = Path(directory)
                        home = temporary / "home"
                        sudo_home = temporary / "sudo-home"
                        scripts = temporary / "scripts"
                        calls = temporary / "calls"
                        for path in (home, sudo_home, scripts):
                            path.mkdir()
                        if existing:
                            self._existing_user_files(home)
                            self._existing_user_files(sudo_home)
                        for cli in ("claude", "codex", "node"):
                            script = scripts / f"{cli}.sh"
                            script.write_text(
                                "#!/usr/bin/env bash\n"
                                f"printf '%s\\n' \"{cli} $*\" >> \"$BOOTSTRAP_TEST_CALLS\"\n"
                            )
                            script.chmod(0o755)
                        before = {path: self._snapshot(path) for path in (home, sudo_home)}
                        environment = dict(
                            os.environ,
                            HOME=str(home),
                            SUDO_USER="bootstrap-test-user" if sudo_wrapper else "",
                            KIT_NO_CACHE="1",
                            BOOTSTRAP_TEST_CALLS=str(calls),
                            BOOTSTRAP_TEST_SCRIPTS=str(scripts),
                            BOOTSTRAP_TEST_TTY=str(int(terminal)),
                            BOOTSTRAP_TEST_SUDO=str(int(sudo_wrapper)),
                            BOOTSTRAP_TEST_SUDO_HOME=str(sudo_home),
                        )
                        for run in range(1, 3):
                            result = subprocess.run(
                                ["bash", "-c", harness, "bootstrap-test", *args],
                                cwd=ROOT, env=environment, capture_output=True, text=True,
                                timeout=10,
                            )
                            self.assertEqual(result.returncode, 0, result.stderr)
                            self.assertEqual(calls.read_text().splitlines(), expected * run)
                            for path in (home, sudo_home):
                                self.assertEqual(self._snapshot(path), before[path])

    def test_bootstrap_help_explains_project_scope_and_legacy_flag(self):
        with tempfile.TemporaryDirectory() as home:
            result = subprocess.run(
                ["bash", "./bootstrap.sh", "--help"], cwd=ROOT,
                env=dict(os.environ, HOME=home, SUDO_USER=""),
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn(".claude/skills for Claude Code", result.stdout)
            self.assertIn(".agents/skills", result.stdout)
            self.assertIn("Legacy flag: select headless mode", result.stdout)
            self.assertEqual(list(Path(home).iterdir()), [])


if __name__ == "__main__":
    unittest.main()
