"""Check project discovery and portable preferences without starting Pi."""

import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = ROOT / "configs" / "pi-manager"
validate_profile = runpy.run_path(str(PROFILE_DIR / "check.py"))["validate"]


class PiProfileTests(unittest.TestCase):
    def setUp(self):
        self.profile = {
            "version": 1,
            "shared": {},
            "extensions": [],
            "cli": {"keybindings": {}},
            "desktop": {},
        }

    def test_repository_profile_is_valid(self):
        validate_profile((PROFILE_DIR / "profile.json").read_text(encoding="utf-8"))

    def test_empty_and_selected_preferences(self):
        self.assertEqual(validate_profile(json.dumps(self.profile)), (0, 0, 0, 0))
        self.profile["shared"] = {
            "defaultProvider": "example",
            "defaultModel": "example/model-1.0",
            "defaultThinkingLevel": "high",
        }
        self.profile["extensions"] = [
            "npm:@example/pi-demo@1.2.3",
            "git:github.com/example/pi-demo@v1",
            "repo:configs/pi-demo",
        ]
        self.profile["cli"]["keybindings"] = {
            "app.session.new": "ctrl+shift+n",
            "app.session.tree": ["ctrl+shift+t", "alt+shift+t"],
            "tui.altScreen.pageUp": [],
        }
        self.profile["desktop"] = {"language": "zh", "theme": "system"}
        self.assertEqual(validate_profile(json.dumps(self.profile)), (3, 3, 3, 2))

    def test_reject_unsupported_fields_without_echoing_values(self):
        for field, value in (
            ("version", True),
            ("auth", {"key": "never-print-this"}),
            ("shared", {"defaultModel": "unpaired"}),
            ("shared", {"apiKey": "never-print-this"}),
            ("shared", {"defaultThinkingLevel": "unknown"}),
            ("extensions", ["npm:demo", "npm:demo"]),
            ("extensions", ["https://never-print-this@example.org/private"]),
            ("extensions", ["repo:configs/../private"]),
            ("cli", {"keybindings": {"app.session.new": 3}}),
            ("desktop", {"recentProjects": ["/never-print-this"]}),
            ("desktop", {"language": "unknown"}),
        ):
            with self.subTest(field=field):
                with self.assertRaises(ValueError) as raised:
                    validate_profile(json.dumps({**self.profile, field: value}))
                self.assertNotIn("never-print-this", str(raised.exception))

    def test_duplicate_keys_do_not_silently_override_preferences(self):
        with self.assertRaisesRegex(ValueError, "重复字段"):
            validate_profile('{"version":1,"version":2}')


@unittest.skipUnless(shutil.which("codex"), "Codex CLI unavailable")
class PiManagerTests(unittest.TestCase):
    def test_agent_and_standalone_skill_are_project_scoped(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            profile = home / ".codex"
            profile.mkdir()
            outside = home / "outside"
            outside.mkdir()
            (profile / "config.toml").write_text(
                "".join(
                    f'[projects.{json.dumps(str(path))}]\ntrust_level = "trusted"\n'
                    for path in (ROOT, outside)
                ),
                encoding="utf-8",
            )
            for cwd in (ROOT, outside):
                with self.subTest(cwd=cwd):
                    result = subprocess.run(
                        ["codex", "debug", "prompt-input", "Discovery check"],
                        cwd=cwd,
                        env={
                            "HOME": directory,
                            "CODEX_HOME": str(profile),
                            "PATH": os.environ["PATH"],
                            "LANG": "C.UTF-8",
                        },
                        stdin=subprocess.DEVNULL,
                        capture_output=True,
                        text=True,
                        timeout=30,
                        check=True,
                    )
                    items = json.loads(result.stdout)
                    # A name in AGENTS.md alone does not register a role or a Skill.
                    # Without custom roles, Codex can omit agent_type altogether.
                    properties = [
                        tool["parameters"]["properties"]
                        for item in items
                        for group in item.get("tools", [])
                        for tool in group.get("tools", [])
                        if tool.get("name") == "spawn_agent"
                    ]
                    self.assertTrue(
                        properties, "Codex did not expose the spawn_agent tool"
                    )
                    roles = [
                        p.get("agent_type", {}).get("description", "")
                        for p in properties
                    ]
                    self.assertEqual(
                        any("pi-manager:" in role for role in roles), cwd == ROOT
                    )
                    if cwd == ROOT:
                        description = next(r for r in roles if "pi-manager:" in r)
                        manager = description.partition("pi-manager:")[2].partition(
                            "}"
                        )[0]
                        for target in (
                            "Pi CLI",
                            "Pi Desktop",
                            "pi-reset",
                            "个人配置方案",
                        ):
                            self.assertIn(target, manager)
                    skills = [
                        part.get("text", "")
                        for item in items
                        if item.get("role") == "developer"
                        for part in item.get("content", [])
                    ]
                    self.assertEqual(
                        any("- pi-reset:" in text for text in skills), cwd == ROOT
                    )
                    # Ephemeral parents have no saved history to pass to the child.
                    routing = [
                        line
                        for item in items
                        for part in item.get("content", [])
                        for line in part.get("text", "").splitlines()
                        if 'agent_type="pi-manager"' in line
                    ]
                    self.assertEqual(
                        any('fork_turns="none"' in line for line in routing),
                        cwd == ROOT,
                    )
