"""Isolated unit tests for configs/codex-manager/sync.py."""

from __future__ import annotations

import importlib.util
import io
import json
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

try:
    import tomllib
except ModuleNotFoundError:
    tomllib = None


REPO_ROOT = Path(__file__).resolve().parents[1]
SYNC_SCRIPT = REPO_ROOT / "configs" / "codex-manager" / "sync.py"
REPO_PROFILE = REPO_ROOT / "configs" / "codex-manager" / "profile.json"
EMPTY_PROFILE = {"version": 1, "settings": {}}


def _load_sync_module(script_path: Path):
    spec = importlib.util.spec_from_file_location("codex_sync_test_mod", script_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class CodexSyncTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        if tomllib is None:
            raise unittest.SkipTest("configs/codex-manager/sync.py 需要 Python 3.11+（tomllib）")

    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="codex-sync-test-")
        self.root = Path(self._tmp.name)
        self.home = self.root / "home"
        self.home.mkdir(mode=0o700)
        self.codex_home = self.root / "codex-home"
        self.sandbox_repo = self.root / "sandbox-repo"
        self.script_dir = self.sandbox_repo / "configs" / "codex-manager"
        self.script_dir.mkdir(parents=True)
        self.script = self.script_dir / "sync.py"
        self.profile = self.script_dir / "profile.json"
        shutil.copy2(SYNC_SCRIPT, self.script)
        self.write_profile(EMPTY_PROFILE)
        self.backup_root = self.home / ".local" / "state" / "codex-manager"

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def env(self, *, codex_home: str | None = "DEFAULT", home: str | None = None) -> dict[str, str]:
        result = {
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
            "HOME": home if home is not None else str(self.home),
            "LANG": "C.UTF-8",
            "LC_ALL": "C.UTF-8",
        }
        if codex_home == "DEFAULT":
            result["CODEX_HOME"] = str(self.codex_home)
        elif codex_home is not None:
            result["CODEX_HOME"] = codex_home
        return result

    def run_cli(
        self,
        *args: str,
        codex_home: str | None = "DEFAULT",
        home: str | None = None,
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-B", str(self.script), *args],
            env=self.env(codex_home=codex_home, home=home),
            capture_output=True,
            text=True,
            timeout=15,
        )

    def write_profile(self, data: object) -> None:
        self.profile.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    def write_config(self, text: str, mode: int = 0o600, codex_dir: Path | None = None) -> Path:
        target_dir = codex_dir or self.codex_home
        target_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
        cfg = target_dir / "config.toml"
        cfg.write_bytes(text.encode("utf-8"))
        os.chmod(cfg, mode)
        return cfg

    def backup_entries(self, backup_root: Path | None = None) -> list[Path]:
        root = backup_root or self.backup_root
        return sorted(root.iterdir()) if root.exists() else []

    def test_repo_profile_valid_structure(self) -> None:
        mod = _load_sync_module(SYNC_SCRIPT)
        parsed = mod.parse_profile(REPO_PROFILE.read_bytes())
        self.assertEqual(parsed["version"], 1)
        self.assertIsInstance(parsed["settings"], dict)

    def test_default_diff_and_categories_without_side_effects(self) -> None:
        self.write_profile(
            {
                "version": 1,
                "settings": {
                    "model": "gpt-6.3-astra",
                    "model_reasoning_effort": "high",
                    "model_verbosity": "medium",
                },
            }
        )
        self.write_config(
            'model = "gpt-5.4"\n'
            'model_reasoning_effort = "high"\n'
            "hide_agent_reasoning = true\n"
            'openai_api_key = "sk-proj-TOPSECRET-VALUE"\n'
        )
        proc = self.run_cli()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("双方不同：model", proc.stdout)
        self.assertIn("仅本机：hide_agent_reasoning", proc.stdout)
        self.assertIn("仅方案：model_verbosity", proc.stdout)
        self.assertIn("一致：model_reasoning_effort", proc.stdout)
        for secret in ("gpt-6.3-astra", "gpt-5.4", "openai_api_key", "sk-proj-TOPSECRET-VALUE"):
            self.assertNotIn(secret, proc.stdout + proc.stderr)
        self.assertFalse(self.backup_root.exists())

    def test_diff_rejects_apply_and_supports_field_filter(self) -> None:
        self.assertNotEqual(self.run_cli("diff", "--apply").returncode, 0)
        self.assertNotEqual(self.run_cli("--apply").returncode, 0)

        self.write_profile({"version": 1, "settings": {"model": "gpt-5.4", "model_verbosity": "low"}})
        self.write_config('model = "gpt-6.1-sol"\nhide_agent_reasoning = false\n')
        filtered = self.run_cli("diff", "--field", "model")
        self.assertEqual(filtered.returncode, 0, filtered.stderr)
        self.assertIn("双方不同：model", filtered.stdout)
        self.assertIn("仅本机：无", filtered.stdout)
        self.assertIn("仅方案：无", filtered.stdout)

    def test_diff_marks_unsupported_local_value_and_allows_independent_fields(self) -> None:
        self.write_profile({"version": 1, "settings": {"model": "gpt-5.4"}})
        self.write_config(
            'model = "sk-proj-LEAKY-MODEL"\n'
            "hide_agent_reasoning = true\n"
            'agents = "invalid-shape"\n'
        )
        diff_proc = self.run_cli("diff")
        self.assertEqual(diff_proc.returncode, 0, diff_proc.stderr)
        self.assertIn("同步工具不支持的本机值：", diff_proc.stdout)
        self.assertIn("model", diff_proc.stdout)
        self.assertNotIn("sk-proj-LEAKY-MODEL", diff_proc.stdout + diff_proc.stderr)
        self.assertNotIn("invalid-shape", diff_proc.stdout + diff_proc.stderr)

        save_valid = self.run_cli("save", "--field", "hide_agent_reasoning", "--apply")
        self.assertEqual(save_valid.returncode, 0, save_valid.stderr)
        saved = json.loads(self.profile.read_text(encoding="utf-8"))
        self.assertEqual(saved["settings"]["hide_agent_reasoning"], True)
        self.assertEqual(saved["settings"]["model"], "gpt-5.4")

    def test_legacy_agents_max_threads_conflict_handling(self) -> None:
        self.write_profile(
            {
                "version": 1,
                "settings": {
                    "model": "gpt-6.3-astra",
                    "agents.max_concurrent_threads_per_session": 8,
                },
            }
        )
        cfg = self.write_config(
            'model = "gpt-5.4"\n'
            "[agents]\n"
            "max_threads = 3\n"
            "max_concurrent_threads_per_session = 4\n"
        )
        before_cfg = cfg.read_bytes()
        before_prof = self.profile.read_bytes()

        # diff hints legacy key without leaking its value
        diff_proc = self.run_cli("diff")
        self.assertEqual(diff_proc.returncode, 0, diff_proc.stderr)
        self.assertIn("agents.max_threads", diff_proc.stdout)
        self.assertNotIn("= 3", diff_proc.stdout)

        # restore involving concurrency is blocked (both default and explicit --field)
        for extra in ((), ("--apply",), ("--field", "agents.max_concurrent_threads_per_session", "--apply")):
            res = self.run_cli("restore", *extra)
            self.assertNotEqual(res.returncode, 0)
            self.assertIn("max_threads", res.stderr)
            self.assertEqual(cfg.read_bytes(), before_cfg)

        # save involving concurrency is blocked
        sav = self.run_cli("save", "--field", "agents.max_concurrent_threads_per_session", "--apply")
        self.assertNotEqual(sav.returncode, 0)
        self.assertIn("max_threads", sav.stderr)
        self.assertEqual(self.profile.read_bytes(), before_prof)

        # restoring or saving unrelated model still succeeds and leaves max_threads untouched
        res_model = self.run_cli("restore", "--field", "model", "--apply")
        self.assertEqual(res_model.returncode, 0, res_model.stderr)
        parsed = tomllib.loads(cfg.read_text(encoding="utf-8"))
        self.assertEqual(parsed["model"], "gpt-6.3-astra")
        self.assertEqual(parsed["agents"]["max_threads"], 3)
        self.assertEqual(parsed["agents"]["max_concurrent_threads_per_session"], 4)

        sav_model = self.run_cli("save", "--field", "model", "--apply")
        self.assertEqual(sav_model.returncode, 0, sav_model.stderr)

    def test_repo_boundary_blocks_backup_and_codex_home_without_git_allows_parent_home(self) -> None:
        # sandbox_repo has NO .git directory
        self.assertFalse((self.sandbox_repo / ".git").exists())
        self.write_profile({"version": 1, "settings": {"model": "gpt-6.3-astra"}})

        # Case 1: HOME=<repo>/testhome, external CODEX_HOME with private config -> backup rejected, zero residue
        repo_home = self.sandbox_repo / "testhome"
        repo_home.mkdir(mode=0o700)
        cfg = self.write_config('model = "gpt-5.4"\nopenai_api_key = "sk-proj-PRIVATE"\n')
        before_cfg = cfg.read_bytes()
        proc_bk = self.run_cli("restore", "--apply", home=str(repo_home))
        self.assertNotEqual(proc_bk.returncode, 0)
        self.assertEqual(cfg.read_bytes(), before_cfg)
        self.assertFalse((repo_home / ".local").exists())

        # Case 2: CODEX_HOME=<repo>/.codex rejected whether config.toml exists or not
        repo_codex = self.sandbox_repo / ".codex"
        for action in (("diff",), ("restore", "--apply")):
            proc_nc = self.run_cli(*action, codex_home=str(repo_codex))
            self.assertNotEqual(proc_nc.returncode, 0)
            self.assertFalse(repo_codex.exists())

        repo_cfg = self.write_config('model = "gpt-5.4"\n', codex_dir=repo_codex)
        before_repo_cfg = repo_cfg.read_bytes()
        proc_ex = self.run_cli("restore", "--apply", codex_home=str(repo_codex))
        self.assertNotEqual(proc_ex.returncode, 0)
        self.assertEqual(repo_cfg.read_bytes(), before_repo_cfg)
        shutil.rmtree(repo_codex)

        # Case 3: Normal layout where HOME is an ancestor of <repo> MUST succeed
        parent_home = self.root
        parent_codex = parent_home / ".codex"
        parent_cfg = self.write_config('model = "gpt-5.4"\n', codex_dir=parent_codex)
        proc_ok = self.run_cli("restore", "--apply", codex_home=None, home=str(parent_home))
        self.assertEqual(proc_ok.returncode, 0, proc_ok.stderr)
        self.assertEqual(
            tomllib.loads(parent_cfg.read_text(encoding="utf-8"))["model"],
            "gpt-6.3-astra",
        )
        parent_backups = self.backup_entries(parent_home / ".local" / "state" / "codex-manager")
        self.assertEqual(len(parent_backups), 1)
        self.assertFalse(parent_backups[0].is_relative_to(self.sandbox_repo))

    def test_empty_profile_restore_creates_no_directories(self) -> None:
        for extra in ((), ("--apply",)):
            proc = self.run_cli("restore", *extra)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("为空", proc.stdout)
            self.assertFalse(self.codex_home.exists())
            self.assertFalse(self.backup_root.exists())

    def test_save_requires_field_preview_apply_merge_and_idempotency(self) -> None:
        self.write_profile({"version": 1, "settings": {"model_verbosity": "low"}})
        self.write_config(
            'model = "gpt-6.3-astra"\n'
            'model_reasoning_effort = "xhigh"\n'
            'plan_mode_reasoning_effort = "ultra"\n'
            'model_reasoning_summary = "detailed"\n'
            "hide_agent_reasoning = true\n"
            "\n"
            "[agents]\n"
            'default_subagent_model = "gpt-6-luna"\n'
            'default_subagent_reasoning_effort = "persistent"\n'
            "max_concurrent_threads_per_session = 16\n"
        )
        self.assertNotEqual(self.run_cli("save").returncode, 0)

        before_profile = self.profile.read_bytes()
        preview = self.run_cli(
            "save", "--field", "model", "--field", "agents.max_concurrent_threads_per_session"
        )
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertIn("仅预览，未写入", preview.stdout)
        self.assertEqual(self.profile.read_bytes(), before_profile)
        self.assertEqual(self.backup_entries(), [])

        applied = self.run_cli(
            "save",
            "--field", "model",
            "--field", "model_reasoning_effort",
            "--field", "plan_mode_reasoning_effort",
            "--field", "model_reasoning_summary",
            "--field", "hide_agent_reasoning",
            "--field", "agents.default_subagent_model",
            "--field", "agents.default_subagent_reasoning_effort",
            "--field", "agents.max_concurrent_threads_per_session",
            "--apply",
        )
        self.assertEqual(applied.returncode, 0, applied.stderr)
        saved = json.loads(self.profile.read_text(encoding="utf-8"))
        self.assertEqual(
            saved,
            {
                "version": 1,
                "settings": {
                    "model": "gpt-6.3-astra",
                    "model_reasoning_effort": "xhigh",
                    "plan_mode_reasoning_effort": "ultra",
                    "model_reasoning_summary": "detailed",
                    "model_verbosity": "low",
                    "hide_agent_reasoning": True,
                    "agents.default_subagent_model": "gpt-6-luna",
                    "agents.default_subagent_reasoning_effort": "persistent",
                    "agents.max_concurrent_threads_per_session": 16,
                },
            },
        )
        self.assertEqual(sorted(p.name for p in self.script_dir.iterdir()), ["profile.json", "sync.py"])
        backups = self.backup_entries()
        self.assertEqual(len(backups), 1)
        self.assertEqual(stat.S_IMODE(backups[0].stat().st_mode), 0o700)
        self.assertEqual((backups[0] / "profile.json").read_bytes(), before_profile)

        again = self.run_cli("save", "--field", "model", "--apply")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("已匹配，无需写入", again.stdout)
        self.assertEqual(len(self.backup_entries()), 1)

    def test_save_rejects_missing_or_invalid_local_values_without_overwriting(self) -> None:
        self.write_profile({"version": 1, "settings": {"model": "gpt-5.4"}})
        self.write_config(
            'model = "gpt-5-free-text-secret"\n'
            "hide_agent_reasoning = 1\n"
            "[agents]\n"
            "max_concurrent_threads_per_session = 129\n"
        )
        before = self.profile.read_bytes()
        for field in (
            "model",
            "model_verbosity",
            "hide_agent_reasoning",
            "agents.max_concurrent_threads_per_session",
        ):
            proc = self.run_cli("save", "--field", field, "--apply")
            self.assertNotEqual(proc.returncode, 0, field)
            self.assertNotIn("gpt-5-free-text-secret", proc.stdout + proc.stderr)
            self.assertEqual(self.profile.read_bytes(), before)
        self.assertEqual(self.backup_entries(), [])

    def test_restore_new_file_permissions_preview_selective_and_idempotency(self) -> None:
        self.write_profile(
            {
                "version": 1,
                "settings": {
                    "model": "gpt-5-codex",
                    "model_reasoning_effort": "medium",
                    "agents.default_subagent_model": "gpt-6.1-sol",
                    "agents.max_concurrent_threads_per_session": 8,
                },
            }
        )
        self.assertNotEqual(self.run_cli("restore", "--field", "model_verbosity", "--apply").returncode, 0)
        self.assertFalse(self.codex_home.exists())

        preview = self.run_cli("restore")
        self.assertEqual(preview.returncode, 0, preview.stderr)
        self.assertIn("仅预览，未写入", preview.stdout)
        self.assertFalse(self.codex_home.exists())

        sel = self.run_cli("restore", "--field", "model", "--apply")
        self.assertEqual(sel.returncode, 0, sel.stderr)
        cfg = self.codex_home / "config.toml"
        self.assertEqual(stat.S_IMODE(cfg.stat().st_mode), 0o600)
        self.assertEqual(tomllib.loads(cfg.read_text(encoding="utf-8")), {"model": "gpt-5-codex"})
        self.assertEqual(self.backup_entries(), [])

        os.chmod(cfg, 0o640)
        before_cfg = cfg.read_bytes()
        full = self.run_cli("restore", "--apply")
        self.assertEqual(full.returncode, 0, full.stderr)
        self.assertEqual(stat.S_IMODE(cfg.stat().st_mode), 0o640)
        self.assertEqual(
            tomllib.loads(cfg.read_text(encoding="utf-8")),
            {
                "model": "gpt-5-codex",
                "model_reasoning_effort": "medium",
                "agents": {
                    "default_subagent_model": "gpt-6.1-sol",
                    "max_concurrent_threads_per_session": 8,
                },
            },
        )
        backups = self.backup_entries()
        self.assertEqual(len(backups), 1)
        backed = backups[0] / "config.toml"
        self.assertEqual(backed.read_bytes(), before_cfg)
        self.assertEqual(stat.S_IMODE(backed.stat().st_mode), 0o640)

        again = self.run_cli("restore", "--apply")
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertIn("已匹配，无需写入", again.stdout)
        self.assertEqual(len(self.backup_entries()), 1)

    def test_complex_toml_preservation_comments_multiline_tables_crlf_and_types(self) -> None:
        self.write_profile(
            {
                "version": 1,
                "settings": {
                    "model": "gpt-6.3-astra",
                    "model_reasoning_effort": "high",
                    "hide_agent_reasoning": True,
                    "agents.default_subagent_model": "gpt-6.1-sol",
                    "agents.default_subagent_reasoning_effort": "low",
                    "agents.max_concurrent_threads_per_session": 12,
                },
            }
        )
        original = (
            "# Header comment\r\n"
            '# model = "commented-out"\r\n'
            'developer_instructions = """\r\n'
            'model = "gpt-5.4"\r\n'
            "[agents]\r\n"
            'default_subagent_model = "gpt-5.4"\r\n'
            '"""\r\n'
            "literal_doc = '''\r\n"
            "model = 'gpt-5.4'\r\n"
            "'''\r\n"
            'model = "gpt-5.4" # keep inline model comment\r\n'
            'model_provider = "openai"\r\n'
            "hide_agent_reasoning = 1 # int 1 must NOT match bool true\r\n"
            "unrelated_nan = nan\r\n"
            "\r\n"
            "# Profiles section\r\n"
            "[profiles.fast]\r\n"
            'model = "gpt-5.4"\r\n'
            'model_reasoning_effort = "minimal"\r\n'
            "\r\n"
            "# Agents section\r\n"
            "[agents] # agents inline comment\r\n"
            "# keep agents comment\r\n"
            'default_subagent_model = "gpt-5-codex" # keep subagent comment\r\n'
            "max_concurrent_threads_per_session = true # bool true must NOT match int 12\r\n"
            "custom_agent_flag = true\r\n"
            "\r\n"
            "# Sub-table comment\r\n"
            "[agents.reviewer]\r\n"
            'default_subagent_model = "gpt-5-codex"\r\n'
            "\r\n"
            "[[mcp_servers]]\r\n"
            'name = "demo"\r\n'
        )
        cfg = self.write_config(original)
        proc = self.run_cli("restore", "--apply")
        self.assertEqual(proc.returncode, 0, proc.stderr)

        updated = cfg.read_bytes().decode("utf-8")
        self.assertIn("\r\n", updated)
        self.assertNotIn("\n", updated.replace("\r\n", ""))
        for snippet in (
            "# Header comment\r\n",
            '# model = "commented-out"\r\n',
            "# keep inline model comment\r\n",
            "# keep subagent comment\r\n",
            "# keep agents comment\r\n",
            'model_provider = "openai"\r\n',
        ):
            self.assertIn(snippet, updated)

        parsed = tomllib.loads(updated)
        self.assertEqual(parsed["model"], "gpt-6.3-astra")
        self.assertEqual(parsed["model_reasoning_effort"], "high")
        self.assertIs(parsed["hide_agent_reasoning"], True)
        self.assertIn('model = "gpt-5.4"', parsed["developer_instructions"])
        self.assertIn("model = 'gpt-5.4'", parsed["literal_doc"])
        self.assertEqual(parsed["profiles"]["fast"]["model"], "gpt-5.4")
        self.assertEqual(parsed["agents"]["default_subagent_model"], "gpt-6.1-sol")
        self.assertEqual(parsed["agents"]["default_subagent_reasoning_effort"], "low")
        self.assertIs(type(parsed["agents"]["max_concurrent_threads_per_session"]), int)
        self.assertEqual(parsed["agents"]["max_concurrent_threads_per_session"], 12)
        self.assertIs(parsed["agents"]["custom_agent_flag"], True)
        self.assertEqual(parsed["agents"]["reviewer"]["default_subagent_model"], "gpt-5-codex")
        self.assertEqual(parsed["mcp_servers"], [{"name": "demo"}])

    def test_restore_appends_agents_table_when_only_subtable_exists(self) -> None:
        self.write_profile(
            {
                "version": 1,
                "settings": {
                    "agents.default_subagent_model": "gpt-6.1-sol",
                    "agents.max_concurrent_threads_per_session": 6,
                },
            }
        )
        cfg = self.write_config('[agents.reviewer]\ndefault_subagent_model = "gpt-5-codex"\n')
        proc = self.run_cli("restore", "--apply")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        parsed = tomllib.loads(cfg.read_text(encoding="utf-8"))
        self.assertEqual(parsed["agents"]["default_subagent_model"], "gpt-6.1-sol")
        self.assertEqual(parsed["agents"]["max_concurrent_threads_per_session"], 6)
        self.assertEqual(parsed["agents"]["reviewer"]["default_subagent_model"], "gpt-5-codex")

    def test_conservative_refusal_of_unsupported_toml_forms(self) -> None:
        cases = [
            ({"model": "gpt-6.3-astra"}, 'model = """\ngpt-5.4\n"""\n'),
            ({"agents.default_subagent_model": "gpt-6.3-astra"}, 'agents = { default_subagent_model = "gpt-5.4" }\n'),
            ({"agents.max_concurrent_threads_per_session": 4}, 'agents = { default_subagent_model = "gpt-5.4" }\n'),
            ({"agents.default_subagent_model": "gpt-6.3-astra"}, 'agents.default_subagent_model = "gpt-5.4"\n'),
            ({"agents.max_concurrent_threads_per_session": 4}, 'agents.default_subagent_model = "gpt-5.4"\n'),
            ({"agents.max_concurrent_threads_per_session": 4}, 'agents = "not-a-table"\n'),
        ]
        for idx, (settings, toml_text) in enumerate(cases):
            with self.subTest(case=idx):
                self.write_profile({"version": 1, "settings": settings})
                cfg = self.write_config(toml_text)
                before = cfg.read_bytes()
                self.assertNotEqual(self.run_cli("restore", "--apply").returncode, 0)
                self.assertEqual(cfg.read_bytes(), before)

    def test_validation_and_secrecy_for_unknown_and_invalid_inputs(self) -> None:
        mod = _load_sync_module(self.script)
        for good_model in (
            "gpt-6.3-astra", "gpt-6.1-sol", "gpt-6-luna", "gpt-5.4",
            "gpt-5-codex", "gpt-5.3-codex-spark", "gpt-4o-mini", "gpt-5.4-2026-03-01",
        ):
            self.assertTrue(mod.is_valid_value("model", good_model), good_model)
        for bad_model in (
            "gpt-5-custom-note", "gpt-5-sk-proj-1234", "sk-proj-1234",
            "claude-4-opus", "openai/gpt-5.4", "gpt-0", "gpt-5.4\n", "GPT-5.4", "", 123,
        ):
            self.assertFalse(mod.is_valid_value("model", bad_model), repr(bad_model))

        for effort in ("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra", "persistent"):
            self.assertTrue(mod.is_valid_value("model_reasoning_effort", effort))
        for bad_effort in ("", "super", "HIGH", True, 1):
            self.assertFalse(mod.is_valid_value("model_reasoning_effort", bad_effort))
        for bad_int in (0, -1, 129, True, False, 4.0, "4"):
            self.assertFalse(mod.is_valid_value("agents.max_concurrent_threads_per_session", bad_int))
        self.assertTrue(mod.is_valid_value("agents.max_concurrent_threads_per_session", 1))
        self.assertTrue(mod.is_valid_value("agents.max_concurrent_threads_per_session", 128))
        self.assertFalse(mod.is_valid_value("hide_agent_reasoning", 1))
        self.assertFalse(mod.is_valid_value("hide_agent_reasoning", "true"))

        unk = self.run_cli("save", "--field", "secret_unknown_field_xyz")
        self.assertNotEqual(unk.returncode, 0)
        self.assertNotIn("secret_unknown_field_xyz", unk.stdout + unk.stderr)

        bad_profiles = [
            '{"version": 1, "version": 1, "settings": {}}',
            '{"version": 2, "settings": {}}',
            '{"version": true, "settings": {}}',
            '{"version": 1, "settings": {}, "extra": 1}',
            '{"version": 1, "settings": {"secret_unknown_key": "secret_val_999"}}',
            '{"version": 1, "settings": {"agents": {"default_subagent_model": "gpt-5.4"}}}',
            '{"version": 1, "settings": {"model": "sk-proj-PROFILE-SECRET"}}',
            '{"version": 1, "settings": {"agents.max_concurrent_threads_per_session": NaN}}',
        ]
        for raw_json in bad_profiles:
            self.profile.write_text(raw_json, encoding="utf-8")
            proc = self.run_cli("diff")
            self.assertNotEqual(proc.returncode, 0, raw_json)
            for leak in ("secret_unknown_key", "secret_val_999", "sk-proj-PROFILE-SECRET"):
                self.assertNotIn(leak, proc.stdout + proc.stderr)

        self.write_profile(EMPTY_PROFILE)
        self.write_config('api_key = "sk-proj-BROKEN-SECRET"\nmodel = [unclosed\n')
        broken = self.run_cli("diff")
        self.assertNotEqual(broken.returncode, 0)
        self.assertNotIn("sk-proj-BROKEN-SECRET", broken.stdout + broken.stderr)

    def test_security_rejects_relative_symlink_hardlink_fifo_and_wrong_owner(self) -> None:
        self.write_profile({"version": 1, "settings": {"model": "gpt-5.4"}})
        self.assertNotEqual(self.run_cli("diff", codex_home="relative/codex").returncode, 0)

        real_dir = self.root / "real-codex"
        real_dir.mkdir(mode=0o700)
        sym_dir = self.root / "sym-codex"
        sym_dir.symlink_to(real_dir)
        self.assertNotEqual(self.run_cli("restore", "--apply", codex_home=str(sym_dir)).returncode, 0)

        self.codex_home.mkdir(parents=True, exist_ok=True, mode=0o700)
        target_outside = self.root / "outside.toml"
        target_outside.write_text('model = "gpt-5.4"\n', encoding="utf-8")
        cfg = self.codex_home / "config.toml"

        cfg.symlink_to(target_outside)
        self.assertNotEqual(self.run_cli("diff").returncode, 0)
        cfg.unlink()

        os.link(target_outside, cfg)
        self.assertNotEqual(self.run_cli("diff").returncode, 0)
        cfg.unlink()

        os.mkfifo(cfg, 0o600)
        self.assertNotEqual(self.run_cli("diff").returncode, 0)
        cfg.unlink()

        real_prof = self.root / "real-profile.json"
        real_prof.write_text('{"version": 1, "settings": {}}\n', encoding="utf-8")
        self.profile.unlink()
        self.profile.symlink_to(real_prof)
        self.assertNotEqual(self.run_cli("diff").returncode, 0)
        self.profile.unlink()
        self.write_profile(EMPTY_PROFILE)

        self.write_config('model = "gpt-5.4"\n')
        mod = _load_sync_module(self.script)
        with mock.patch.object(mod.os, "getuid", return_value=os.getuid() + 1):
            with self.assertRaises(mod.SyncError):
                mod.snapshot(self.codex_home / "config.toml", "本机配置")

    def test_backup_failure_aborts_before_modifying_target(self) -> None:
        self.write_profile({"version": 1, "settings": {"model": "gpt-6.3-astra"}})
        cfg = self.write_config('model = "gpt-5.4"\n')
        before = cfg.read_bytes()

        # Overly permissive backup root (0o755)
        self.backup_root.mkdir(parents=True, mode=0o755)
        os.chmod(self.backup_root, 0o755)
        self.assertNotEqual(self.run_cli("restore", "--apply").returncode, 0)
        self.assertEqual(cfg.read_bytes(), before)
        self.backup_root.rmdir()

        # Symlinked backup root
        fake_target = self.root / "fake-state"
        fake_target.mkdir(mode=0o700)
        self.backup_root.symlink_to(fake_target)
        self.assertNotEqual(self.run_cli("restore", "--apply").returncode, 0)
        self.assertEqual(cfg.read_bytes(), before)
        self.backup_root.unlink()

        # Simulated OSError during backup directory creation (works even under root)
        mod = _load_sync_module(self.script)
        with mock.patch.dict(os.environ, self.env(), clear=True):
            with mock.patch.object(mod.tempfile, "mkdtemp", side_effect=OSError("no space")):
                with mock.patch("sys.stdout", new=io.StringIO()):
                    with self.assertRaises(mod.SyncError):
                        mod.execute(["restore", "--apply"])
        self.assertEqual(cfg.read_bytes(), before)

    def test_concurrent_change_aborts_restore_and_save(self) -> None:
        mod = _load_sync_module(self.script)
        real_write_verified = mod._write_verified

        def run_with_mutation(argv: list[str], mutate) -> None:
            def hooked(directory, prefix, data, info, label):
                staged = real_write_verified(directory, prefix, data, info, label)
                if prefix == ".codex-sync-":
                    mutate()
                return staged

            with mock.patch.dict(os.environ, self.env(), clear=True):
                with mock.patch.object(mod, "_write_verified", side_effect=hooked):
                    with mock.patch("sys.stdout", new=io.StringIO()):
                        with self.assertRaises(mod.SyncError):
                            mod.execute(argv)

        # 1. Restore aborts when target config.toml changes concurrently
        self.write_profile({"version": 1, "settings": {"model": "gpt-6.3-astra"}})
        cfg = self.write_config('model = "gpt-5.4"\n')
        run_with_mutation(
            ["restore", "--apply"],
            lambda: cfg.write_text('model = "gpt-6-luna"\n# concurrent edit\n', encoding="utf-8"),
        )
        self.assertIn("# concurrent edit", cfg.read_text(encoding="utf-8"))

        # 2. Restore aborts when source profile.json changes concurrently
        cfg.write_text('model = "gpt-5.4"\n', encoding="utf-8")
        run_with_mutation(
            ["restore", "--apply"],
            lambda: self.write_profile({"version": 1, "settings": {"model": "gpt-6.1-sol"}}),
        )
        self.assertEqual(cfg.read_text(encoding="utf-8"), 'model = "gpt-5.4"\n')

        # 3. Restore to non-existent config.toml aborts when target is concurrently created
        cfg.unlink()
        self.write_profile({"version": 1, "settings": {"model": "gpt-6.3-astra"}})
        run_with_mutation(
            ["restore", "--apply"],
            lambda: cfg.write_text("# brand new user file\n", encoding="utf-8"),
        )
        self.assertEqual(cfg.read_text(encoding="utf-8"), "# brand new user file\n")

        # 4. Save aborts when source config.toml changes concurrently
        self.write_profile(EMPTY_PROFILE)
        cfg.write_text('model = "gpt-5.4"\n', encoding="utf-8")
        before_prof = self.profile.read_bytes()
        run_with_mutation(
            ["save", "--field", "model", "--apply"],
            lambda: cfg.write_text('model = "gpt-6.3-astra"\n', encoding="utf-8"),
        )
        self.assertEqual(self.profile.read_bytes(), before_prof)

        # 5. Save aborts when target profile.json changes concurrently
        self.write_profile(EMPTY_PROFILE)
        cfg.write_text('model = "gpt-5.4"\n', encoding="utf-8")
        run_with_mutation(
            ["save", "--field", "model", "--apply"],
            lambda: self.write_profile({"version": 1, "settings": {"model_verbosity": "high"}}),
        )
        self.assertEqual(
            json.loads(self.profile.read_text(encoding="utf-8")),
            {"version": 1, "settings": {"model_verbosity": "high"}},
        )


if __name__ == "__main__":
    unittest.main()
