"""Synthetic, offline coverage for the portable extension inventory."""

import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

with mock.patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "configs/codex-manager"), *sys.path]):
    import machine_inventory as module


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.home = Path(self.tmp.name)
        self.codex = self.home / ".codex"
        self.codex.mkdir()
        self.config = {"plugins": {}, "skills": {"config": []}}
        self.wrapper = b"#!/bin/sh\nexec example-program\n"
        patcher = mock.patch.object(module, "REVIEWED_WRAPPER_SHA256", hashlib.sha256(self.wrapper).hexdigest())
        patcher.start()
        self.addCleanup(patcher.stop)

    def put(self, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())

    def run_inventory(self):
        return module.inventory(self.home, self.codex, self.config)

    def plugin(self, version="2.12.0"):
        root = self.codex / "plugins/cache" / module.MARKET / module.NAME / version
        self.put(root / ".codex-plugin/plugin.json", {"version": version, "skills": "./skills/",
                 "mcpServers": "./.codex-plugin/mcp.json"})
        self.put(root / "skills/example/SKILL.md", b"managed body must stay local")
        self.put(root / "plugin-runtime/index.js", b"// packaged runtime")
        env = {"AGY_PATH": str(root / "agy-local"), "AGY_SKIP_PERMISSIONS": "false",
               "AGY_SANDBOX": "true", "AGY_UPDATE_CHECK": "off",
               "AGY_MODEL_DELEGATE": "gemini-4-neon-xhigh", "AGY_ON_FAILURE": "strict"}
        if version == "2.12.0":
            self.put(root / "agy-local", self.wrapper)
        else:
            env["AGY_PATH"] = str(self.home / ".local/bin/agy")
        server = {
            "command": "/usr/bin/node", "args": [str(root / "plugin-runtime/index.js")],
            "tool_timeout_sec": 3660, "env": env}
        if version == "2.14.2":
            server["startup_timeout_sec"] = 30
        self.put(root / ".codex-plugin/mcp.json", {"mcpServers": {"antigravity": server}})
        self.config["plugins"][module.PLUGIN] = {"enabled": True}
        return root

    def test_empty_and_all_skill_sources(self):
        self.assertEqual(set(self.run_inventory()), {"machine/extensions.json"})
        for path in [self.home / ".agents/skills/personal/SKILL.md",
                     self.codex / "skills/.system/builtin/SKILL.md",
                     self.home / ".agents/skills/synced/account-a/remote/SKILL.md"]:
            self.put(path, b"body not exported")
        self.config["skills"]["config"] = [{"path": str(path), "enabled": False}]
        raw = self.run_inventory()["machine/extensions.json"]
        skills = json.loads(raw)["skills"]
        self.assertEqual(skills, {"user": ["personal"], "system": ["builtin"],
                                 "account_synced": ["remote"], "account_enabled_overrides": {"remote": False}})
        self.assertNotIn(b"body not exported", raw)
        self.assertTrue(raw.endswith(b"\n"))
        self.assertEqual(raw, module._json(json.loads(raw)))
        self.put(self.codex / "skills/legacy-personal/SKILL.md", b"another local body")
        self.assertEqual(json.loads(self.run_inventory()["machine/extensions.json"])["skills"]["user"],
                         ["legacy-personal", "personal"])

    def test_legacy_and_current_template_and_hashes(self):
        for version in ["2.12.0", "2.14.2"]:
            with self.subTest(version=version):
                root = self.plugin(version)
                if version == "2.14.2":
                    # Both packages are still present. Do not infer activation from version order.
                    with self.assertRaises(ValueError):
                        self.run_inventory()
                    (root.parent / "latest").symlink_to(root, target_is_directory=True)
                result = self.run_inventory()
                self.assertEqual(len(result), 4 if version == "2.12.0" else 3)
                server = json.loads(result["machine/antigravity/mcp.template.json"])["mcpServers"]["antigravity"]
                self.assertEqual(server["command"], "${NODE}")
                if version == "2.14.2":
                    self.assertEqual(server["startup_timeout_sec"], 30)
                self.assertEqual(server["env"]["AGY_PATH"], "${PLUGIN_ROOT}/agy-local" if version == "2.12.0" else "${AGY}")
                hashes = json.loads(result["machine/antigravity/package-checksums.json"])["sha256"]
                self.assertNotIn("agy-local", hashes)
                self.assertNotIn(".codex-plugin/mcp.json", hashes)
                self.assertEqual(hashes["plugin-runtime/index.js"], hashlib.sha256((root / "plugin-runtime/index.js").read_bytes()).hexdigest())
                self.assertNotIn(str(self.home).encode(), b"".join(result.values()))
                self.assertNotIn(b"managed body must stay local", b"".join(result.values()))

    def test_launch_package_must_agree_with_cached_runtime(self):
        root = self.plugin()
        source = self.home / ".local/share/codex/marketplaces" / module.MARKET
        launch = root / ".codex-plugin/mcp.json"
        launch.write_text(launch.read_text().replace(str(root), str(source)))
        self.put(source / "agy-local", self.wrapper)
        entry = "plugin-runtime/index.js"
        self.put(source / entry, b"different runtime")
        with self.assertRaises(ValueError):
            self.run_inventory()
        self.put(source / entry, (root / entry).read_bytes())
        self.assertIn("machine/antigravity/mcp.template.json", self.run_inventory())

    def test_unconfigured_disabled_and_uninstalled_plugins(self):
        root = self.codex / "plugins/cache/catalog/example/1.0.0"
        self.put(root / ".codex-plugin/plugin.json", {"version": "1.0.0"})
        self.config["plugins"]["absent@catalog"] = {"enabled": False}
        plugins = json.loads(self.run_inventory()["machine/extensions.json"])["plugins"]
        self.assertEqual(plugins["example@catalog"], {"version": "1.0.0", "source": "client"})
        self.assertEqual(plugins["absent@catalog"], {"version": None, "source": "configured", "enabled": False})

    def test_credential_untrusted_path_and_wrapper_rejected(self):
        root = self.plugin()
        mcp = root / ".codex-plugin/mcp.json"
        original = json.loads(mcp.read_bytes())
        mutations = [lambda s: s["env"].update(API_KEY="synthetic-secret"),
                     lambda s: s.update(args=["/untrusted/runtime.js"]),
                     lambda s: s["env"].update(AGY_PATH="/untrusted/agy")]
        for mutate in mutations:
            data = json.loads(json.dumps(original))
            mutate(data["mcpServers"]["antigravity"])
            self.put(mcp, data)
            with self.assertRaisesRegex(ValueError, "^" + module.ERROR.replace(".", r"\.") + "$"):
                self.run_inventory()
        self.put(mcp, original)
        self.put(root / "agy-local", self.wrapper + b"# extra code")
        with self.assertRaises(ValueError):
            self.run_inventory()

    def test_symlink_and_malformed_data_rejected_without_details(self):
        root = self.plugin()
        outside = self.home / "private-material"
        self.put(outside, b"synthetic-secret")
        (root / "escape").symlink_to(outside)
        with self.assertRaises(ValueError) as error:
            self.run_inventory()
        self.assertEqual(str(error.exception), module.ERROR)
        (root / "escape").unlink()
        self.put(root / ".codex-plugin/plugin.json", b"invalid synthetic-secret")
        with self.assertRaises(ValueError) as error:
            self.run_inventory()
        self.assertEqual(str(error.exception), module.ERROR)

    def test_claude_manifest_and_latest_alias(self):
        root = self.codex / "plugins/cache/catalog/example/1.0.0"
        self.put(root / ".claude-plugin/plugin.json", {"version": "1.0.0"})
        self.put(root / ".codex-plugin/migrated-command-skills/example/SKILL.md", b"managed")
        (root.parent / "latest").symlink_to(root, target_is_directory=True)
        plugins = json.loads(self.run_inventory()["machine/extensions.json"])["plugins"]
        self.assertEqual(list(plugins), ["example@catalog"])
        self.assertEqual(plugins["example@catalog"]["skill_directories"], [".codex-plugin/migrated-command-skills/example"])


if __name__ == "__main__":
    unittest.main()
