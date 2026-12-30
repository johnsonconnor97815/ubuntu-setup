"""Exercise project entry points without changing user configuration or using a model."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
MANAGERS = {
    "antigravity-manager": ("antigravity-setup",),
    "codex-manager": ("codex-sync", "codex-research-setup", "codex-response-setup",
                      "codex-terminal-setup", "agent-evidence-setup"),
    "pi-manager": ("pi-reset",),
    "local-llm-manager": ("local-llm-setup", "local-llm-reset"),
}


def isolated(home):
    return dict(HOME=str(home), CODEX_HOME=str(home / ".codex"), PATH=os.environ["PATH"],
                LANG="C.UTF-8", PYTHONDONTWRITEBYTECODE="1")


class ManagerModules(unittest.TestCase):
    def test_host_entries_use_ordinary_files(self):
        for name, skills in MANAGERS.items():
            module = ROOT / "modules" / name
            role = ROOT / ".codex/agents" / f"{name}.toml"
            self.assertFalse(role.is_symlink())
            self.assertIn(f"modules/{name}/.codex/agents/{name}.toml", role.read_text())
            for skill in skills:
                hosts = (".agents", ".claude") if skill in {
                    "pi-reset", "agent-evidence-setup", "antigravity-setup",
                    "local-llm-setup", "local-llm-reset",
                } else (".agents",)
                for host in hosts:
                    path = ROOT / host / "skills" / skill / "SKILL.md"
                    self.assertFalse(path.is_symlink() or path.parent.is_symlink())
                    self.assertIn(f"modules/{name}/skills/{skill}/SKILL.md", path.read_text())
                    self.assertIn(f"git submodule update --init -- modules/{name}", path.read_text())
            if (module / "AGENTS.md").is_file():
                for item in (module / "host").rglob("*"):
                    if item.is_file():
                        self.assertEqual(item.read_bytes(), (ROOT / item.relative_to(module / "host")).read_bytes(), item)

    def test_missing_modules_stop_before_install(self):
        with tempfile.TemporaryDirectory() as temp:
            checkout = Path(temp)
            shutil.copytree(ROOT / "lib", checkout / "lib")
            (checkout / "scripts").mkdir()
            for cmd in ("antigravity", "codex-response", "codex-research", "agent-evidence", "pi-reset"):
                script = "pi-reset" if cmd == "pi-reset" else f"scripts/{cmd}.sh"
                shutil.copy2(ROOT / script, checkout / script)
                args = {"pi-reset": ["--help"], "antigravity": ["plan"]}.get(cmd, ["install", "--with-requires"])
                result = subprocess.run(["bash", script, *args], cwd=checkout,
                                        env=isolated(checkout), capture_output=True, text=True, timeout=10)
                self.assertNotEqual(result.returncode, 0)
                manager = {"pi-reset": "pi-manager", "antigravity": "antigravity-manager"}.get(cmd, "codex-manager")
                self.assertIn(f"git submodule update --init -- modules/{manager}", result.stderr)
            self.assertFalse((checkout / ".codex").exists())

    def test_routing_compatibility_commands_require_the_local_module(self):
        relative = Path("configs/codex-routing")
        source = ROOT / "modules/codex-manager" / relative
        with tempfile.TemporaryDirectory() as temp:
            checkout = Path(temp)
            target = checkout / relative
            target.mkdir(parents=True)
            shutil.copy2(ROOT / relative / "_entry.py", target)
            for entry in ("deploy.py", "routing_metrics.py", "codex_antigravity.py"):
                shutil.copy2(ROOT / relative / entry, target / entry, follow_symlinks=False)
                command = [sys.executable, "-IB", relative / entry, "--help"]
                missing = subprocess.run(command, cwd=checkout, env=isolated(checkout),
                                         capture_output=True, text=True, timeout=10)
                self.assertNotEqual(missing.returncode, 0)
                self.assertIn("git submodule update --init -- modules/codex-manager", missing.stderr)
                if source.is_dir():
                    result = subprocess.run(command, cwd=ROOT, env=isolated(checkout),
                                            capture_output=True, text=True, timeout=10)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertIn("usage:", result.stdout)
            self.assertFalse((checkout / ".codex").exists())
            if source.is_dir():
                for name in ("config.toml", "AGENTS.md", "agents/routing_luna.toml",
                             "agents/routing_astra_advisor.toml", "agents/routing_sol.toml"):
                    self.assertTrue((ROOT / relative / name).samefile(source / name))

    def test_codex_module(self):
        module = ROOT / "modules/codex-manager"
        if not (module / ".git").exists():
            self.skipTest("codex-manager not initialized")
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            for command in ([sys.executable, "-B", "modules/codex-manager/configs/codex-manager/sync.py", "diff"],
                            ["./swkit", "codex-response", "plan"], ["./swkit", "agent-evidence", "plan"]):
                subprocess.run(command, cwd=ROOT, env=isolated(home), capture_output=True, check=True, timeout=20)
            self.assertFalse((home / ".codex").exists())
            self.assertFalse((home / ".claude").exists())
            result = subprocess.run([sys.executable, "-B", "configs/codex-manager/sync.py", "diff"],
                                    cwd=module, env=isolated(ROOT), capture_output=True)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("仓库目录".encode(), result.stderr)

    def test_antigravity_distribution(self):
        module = ROOT / "modules/antigravity-manager"
        codex = ROOT / "modules/codex-manager"
        if not all((repo / ".git").exists() for repo in (module, codex)):
            self.skipTest("both managers are needed to compare source and release")
        for package, source, consumer, manifest in [
            ("account", module, codex, "configs/codex-routing/account.lock.json"),
            ("files", codex, module, "native-files.lock.json"),
        ]:
            with self.subTest(package=package):
                locked = json.loads((consumer / manifest).read_bytes())
                present = subprocess.run(["git", "-C", source, "cat-file", "-e",
                                          locked["commit"] + "^{commit}"], capture_output=True)
                if present.returncode:
                    shallow = subprocess.check_output(
                        ["git", "-C", source, "rev-parse", "--is-shallow-repository"])
                    if shallow.strip() == b"true":
                        self.skipTest("source object not present in shallow submodule")
                self.assertEqual(present.returncode, 0, present.stderr)
                result = subprocess.run([sys.executable, "-IB", module / "tools/releases.py", package,
                                         "--codex", codex], capture_output=True, timeout=15)
                self.assertEqual(result.returncode, 0, result.stderr)

    def test_pi_module(self):
        module = ROOT / "modules/pi-manager"
        if not (module / ".git").exists():
            self.skipTest("pi-manager not initialized")
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            for command in ([sys.executable, "-B", "modules/pi-manager/configs/pi-manager/check.py"],
                            ["./pi-reset", "--help"]):
                subprocess.run(command, cwd=ROOT, env=isolated(home), capture_output=True, check=True, timeout=15)
            self.assertFalse((home / ".pi").exists())

    @unittest.skipUnless(shutil.which("codex"), "Codex CLI unavailable")
    def test_project_scoped_discovery(self):
        with tempfile.TemporaryDirectory() as temp:
            home = Path(temp)
            outside = home / "outside"
            outside.mkdir()
            config = home / ".codex"
            config.mkdir()
            (config / "config.toml").write_text("".join(
                f'[projects.{json.dumps(str(p))}]\ntrust_level = "trusted"\n' for p in (ROOT, outside)
            ))
            for cwd in (ROOT, ROOT / "docs", outside):
                with self.subTest(directory=cwd):
                    result = subprocess.run(["codex", "debug", "prompt-input", "Discovery check"],
                                            cwd=cwd, env=isolated(home), stdin=subprocess.DEVNULL,
                                            capture_output=True, check=True, timeout=30)
                    items = json.loads(result.stdout)
                    roles = [tool["parameters"]["properties"].get("agent_type", {}).get("description", "")
                             for item in items for group in item.get("tools", []) for tool in group.get("tools", [])
                             if tool.get("name") == "spawn_agent"]
                    self.assertTrue(roles)
                    lines = [line for item in items if item.get("role") == "developer"
                             for part in item.get("content", []) for line in part.get("text", "").splitlines()]
                    for name, skills in MANAGERS.items():
                        self.assertEqual(any(name + ":" in role for role in roles), cwd != outside, name)
                        for skill in skills:
                            self.assertEqual(any(line.startswith(f"- {skill}:") for line in lines), cwd != outside, skill)
