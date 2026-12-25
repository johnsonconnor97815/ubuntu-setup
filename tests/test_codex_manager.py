"""Exercise project-only Codex discovery with an isolated user and no model call."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CodexManagerTests(unittest.TestCase):
    def test_skill_has_one_portable_source(self):
        link = ROOT / ".agents/skills/codex-sync"
        self.assertTrue(link.is_symlink())
        self.assertFalse(link.readlink().is_absolute())
        self.assertTrue(
            (link / "SKILL.md").samefile(ROOT / "skills/codex-sync/SKILL.md")
        )

    @unittest.skipUnless(shutil.which("codex"), "Codex CLI unavailable")
    def test_discovery_and_routing_are_project_scoped(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            config = home / ".codex"
            config.mkdir()
            outside = home / "outside"
            outside.mkdir()
            (config / "config.toml").write_text(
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
                        env=dict(
                            HOME=directory,
                            CODEX_HOME=str(config),
                            PATH=os.environ["PATH"],
                            LANG="C.UTF-8",
                        ),
                        stdin=subprocess.DEVNULL,
                        capture_output=True,
                        text=True,
                        timeout=30,
                        check=True,
                    )
                    items = json.loads(result.stdout)
                    # A mention in AGENTS.md doesn't register a role or skill.
                    roles = [
                        tool["parameters"]["properties"]
                        .get("agent_type", {})
                        .get("description", "")
                        for item in items
                        for group in item.get("tools", [])
                        for tool in group.get("tools", [])
                        if tool.get("name") == "spawn_agent"
                    ]
                    self.assertTrue(roles)
                    self.assertEqual(
                        any("codex-manager:" in r for r in roles), cwd == ROOT
                    )
                    lines = [
                        (item.get("role"), line)
                        for item in items
                        for part in item.get("content", [])
                        for line in part.get("text", "").splitlines()
                    ]
                    self.assertEqual(
                        any(
                            role == "developer" and line.startswith("- codex-sync:")
                            for role, line in lines
                        ),
                        cwd == ROOT,
                    )
                    self.assertEqual(
                        any(
                            'agent_type="codex-manager"' in line
                            and 'fork_turns="none"' in line
                            for _, line in lines
                        ),
                        cwd == ROOT,
                    )
