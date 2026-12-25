"""Exercise the GitHub workflow without accounts, network or writes to the real home."""

from contextlib import redirect_stdout, redirect_stderr
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

if sys.version_info < (3, 11):
    raise unittest.SkipTest("完整恢复需要 Python 3.11+")

import tomllib

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / "configs/codex-manager"
with mock.patch.object(sys, "path", [str(BASE), *sys.path]):
    import restore_github as restore
    import verify_gemini as check


# Synthetic modules exercise isolation (including Python's own antigravity.py),
# identical phases and the distinction between plan and apply.
INSTALLER = b"""
import os,sys
from pathlib import Path

def main():
    assert 'GH_TOKEN' not in os.environ
    action = sys.argv[1]
    target = Path(os.environ['CODEX_HOME'])
    if action == 'verify':
        return
    if action == 'restore':
        if '--apply' in sys.argv:
            (target/'AGENTS.md').write_text('updated')
        count = int((target/'AGENTS.md').read_text() != 'updated')
        print(f'Restore plan: {count} changed or new files.')
    if action == 'antigravity':
        import antigravity
        antigravity.stage(target, '--apply' in sys.argv)
"""
PLUGIN = b"""
def stage(target, apply):
    if (target/'disabled').exists():
        raise ValueError('Conflicting or disabled')
    if apply:
        assert (target/'AGENTS.md').read_text() == 'updated'
        (target/'enabled').touch()
    if (target/'enabled').exists():
        print('Already matches. No changes.')
"""


def fixture():
    files = dict.fromkeys((*restore.HELPERS, "profile/antigravity.json",
                           *(f"profile/{n}" for n in restore.REQUIRED)), b"fixture")
    files["profile/codex/AGENTS.md"] = b"updated"
    files["profile/user-skills/demo/SKILL.md"] = b"# example"
    hashes = {key[8:]: hashlib.sha256(blob).hexdigest() for key, blob in files.items()}
    files["profile/manifest.json"] = json.dumps({"schema": 1, "sha256": hashes}).encode()
    files.update(zip(restore.MODULES, (INSTALLER, PLUGIN, b"")))
    return files


class GitHubRestoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name)
        self.codex = self.home / "custom codex"
        self.codex.mkdir()
        self.local = self.codex / "AGENTS.md"
        self.local.write_text("original")
        self.enterContext(mock.patch.dict(os.environ, HOME=temp.name, CODEX_HOME=str(self.codex),
                                          GH_TOKEN="fixture-not-for-installer"))
        self.files = fixture()
        self.commit = "5" * 40
        pins = {names: hashlib.sha256(b"".join(hashlib.sha256(self.files[n]).digest()
                                                for n in names)).hexdigest() for names in restore.PINS}
        self.enterContext(mock.patch.object(restore, "PINS", pins))
        self.download = self.enterContext(mock.patch.object(restore, "download", return_value=(self.commit, self.files)))
        self.programs = self.enterContext(mock.patch.object(restore, "check_programs"))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))

    def preview(self):
        restore.restore("https://github.com/example/preference.git")
        return self.out.getvalue().split()[-1]

    def test_preview_then_apply_is_ordered_and_isolated(self):
        plan = self.preview()
        self.download.assert_called_once_with("example/preference")
        self.assertEqual(self.local.read_text(), "original")
        self.assertEqual(list(self.codex.iterdir()), [self.local])
        self.programs.assert_not_called()
        restore.restore("example/preference", True, plan)
        self.assertEqual(self.local.read_text(), "updated")
        self.assertTrue((self.codex / "enabled").exists())
        self.assertIn("快照复核一致", self.out.getvalue())
        self.assertIn("尚需验证", self.out.getvalue())
        self.assertNotIn("fixture-not-for-installer", self.out.getvalue())

    def test_no_source_or_approval_does_not_fetch(self):
        for args in (("",), ("https://not-github.invalid/o/r",), ("o/r", True), ("o/r", False, "a"*64)):
            with self.subTest(args=args), self.assertRaises(restore.RestoreError):
                restore.restore(*args)
        self.download.assert_not_called()

    def test_remote_or_target_changed_stops_before_write(self):
        plan = self.preview()
        for commit, body in (("4"*40, "original"), (self.commit, "later edit")):
            with self.subTest(commit=commit):
                self.local.write_text(body)
                self.download.return_value = (commit, self.files)
                with self.assertRaisesRegex(restore.RestoreError, "已变化"):
                    restore.restore("example/preference", True, plan)
                self.assertEqual(self.local.read_text(), body)
        self.programs.assert_not_called()

    def test_unreviewed_installer_data_or_missing_helper(self):
        for name in (*restore.MODULES, *restore.HELPERS, "profile/antigravity.json", "profile/config.toml"):
            with self.subTest(name=name), mock.patch.dict(self.files, {name: b"changed"}):
                with mock.patch.object(restore, "runner") as runner, self.assertRaises(restore.RestoreError):
                    self.preview()
                runner.assert_not_called()
        self.files.pop(restore.HELPERS[0])
        with self.assertRaises(restore.RestoreError):
            self.preview()

    def test_disabled_plugin_and_missing_dependency_leave_original(self):
        disabled = self.codex / "disabled"
        disabled.touch()
        with self.assertRaisesRegex(restore.RestoreError, "禁用"):
            self.preview()
        disabled.unlink()
        plan = self.preview()
        self.programs.side_effect = restore.RestoreError("Node.js")
        with self.assertRaisesRegex(restore.RestoreError, "Node.js"):
            restore.restore("example/preference", True, plan)
        self.assertEqual(self.local.read_text(), "original")
        self.assertFalse((self.codex / "enabled").exists())

    def test_destination_allowlist_and_symlink(self):
        for name in ("codex/auth.json", "codex/config.toml", "helpers/other", "user-skills/synced/a"):
            with self.subTest(name=name), self.assertRaises(restore.RestoreError):
                restore.destination(name, self.home, self.codex)
        self.local.unlink()
        self.local.symlink_to(self.home / "elsewhere")
        with self.assertRaisesRegex(restore.RestoreError, "软链"):
            self.preview()

    def test_credentials_in_url_are_never_echoed(self):
        with mock.patch.object(sys, "argv", ["restore", "--repo", "https://private-value@github.com/a/b"]):
            with redirect_stderr(io.StringIO()) as failed:
                self.assertNotEqual(restore.main(), 0)
        self.assertNotIn("private-value", failed.getvalue())
        self.download.assert_not_called()


class SourceTests(unittest.TestCase):
    def test_private_canonical_repository_and_commit(self):
        meta = {"private": True, "visibility": "private", "full_name": "Team/Prefs"}
        sha = "b" * 40
        with mock.patch.object(restore, "github", side_effect=[meta, [{"sha": sha}], b"zip"]) as api:
            with mock.patch.object(restore, "snapshot_files", return_value={}) as extract:
                self.assertEqual(restore.download("team/prefs"), (sha, {}))
            self.assertEqual(api.call_args, mock.call(f"repos/team/prefs/zipball/{sha}", archive=True))
            extract.assert_called_once_with(b"zip", sha)
        for mismatch in ({"private": False}, {"visibility": "public"}, {"full_name": "other/prefs"}):
            with mock.patch.object(restore, "github", return_value=meta | mismatch) as api:
                with self.assertRaises(restore.RestoreError):
                    restore.download("team/prefs")
                api.assert_called_once()

    def test_github_login_failure_is_bounded(self):
        failure = subprocess.CompletedProcess([], 1, stderr=b"private response")
        with mock.patch.object(restore.subprocess, "run", return_value=failure):
            with self.assertRaisesRegex(restore.RestoreError, "登录") as ex:
                restore.github("repos/team/prefs")
        self.assertNotIn("private response", str(ex.exception))

    def test_role_skill_and_main_own_their_respective_steps(self):
        instructions = (ROOT / "AGENTS.md").read_text()
        skill = (ROOT / ".agents/skills/codex-sync/SKILL.md").read_text()
        role = tomllib.loads((ROOT / ".codex/agents/codex-manager.toml").read_text())["developer_instructions"]
        for doc in (instructions, role, skill):
            self.assertIn("帮我恢复 Codex 个人配置", doc)
            self.assertIn("GitHub", doc)
        self.assertIn("你不执行 --trial", role)
        self.assertIn("仅主会话", instructions)
        self.assertIn("OWNER/NAME", skill)
        self.assertIn("restore_github.py", skill)
        self.assertIn("verify_gemini.py --trial", skill)
        self.assertIn("sync.py diff", skill)


class RoutingTests(unittest.TestCase):
    """Mock only the native clients. Exercise the real verifier and its file checks."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root / "probe"
        self.base.mkdir()
        self.enterContext(mock.patch.object(check.tempfile, "mkdtemp", return_value=str(self.base)))
        self.enterContext(redirect_stdout(io.StringIO()))
        self.err = self.enterContext(redirect_stderr(io.StringIO()))
        self.calls = []
        self.mode = "retry"
        self.enterContext(mock.patch.object(check, "command", side_effect=self.cli))

    def cli(self, cwd, executable, *args, prompt=None, **kwargs):
        self.calls.append(args)
        if executable == "git":
            if "add" in args:
                args[-1].mkdir()
                (args[-1] / ".git").touch()
            else:
                (args[-1] / ".git").unlink()
                args[-1].rmdir()
            return ""
        if args[0] == "agy_status":
            return json.dumps({"active_here": [], "tiers": ["medium"]})
        if args[0] == "start":
            return "task_fixture"
        if args[0] in ("summary", "finish"):
            return "{}"
        run = {"run_id": "run_first", "tool": args[0], "model": check.MODEL,
               "cwd": str(cwd), "session_id": "same", "lane": "write", "state": "completed"}
        if args[0] == "list_runs":
            if self.mode == "pending":
                run["state"] = "running"
            return json.dumps({"runs": [run]})
        if args[0] == "get_run":
            return json.dumps({"record": "run: run_first"})
        self.assertIn(check.LIMITS, prompt)
        if self.mode in ("pending", "interrupted"):
            raise subprocess.TimeoutExpired("fixture", 1)
        source = json.loads((cwd / "input.json").read_bytes())
        correct = self.mode == "pass" or args[0] == "follow_up"
        if args[0] == "follow_up":
            self.assertEqual(args[1], "same")
            run.update(run_id="run_second", resumed=self.mode != "new_session")
        if self.mode == "outside":
            (cwd / "unknown").touch()
        data = {"label": source["label"], "sum": sum(source["values"]) if correct else 0}
        (cwd / "result.json").write_text(json.dumps(data))
        return json.dumps({"run": run})

    def test_readiness_check_never_delegates(self):
        with mock.patch.object(sys, "argv", ["verify_gemini"]), mock.patch.object(check, "check") as status:
            self.assertEqual(check.main(), 0)
            status.assert_called_once()
        self.assertEqual(self.calls, [])

    def test_pass_and_cleanup(self):
        self.mode = "pass"
        check.trial(self.root, self.root)
        start = next(c for c in self.calls if c[0] == "start")
        self.assertIn("--trial", start)
        self.assertIn(("delegate", "--tier", "medium"), self.calls)
        self.assertIn(("finish", "task_fixture", "pass", "--first", "pass",
                       "--repairs", "0", "--run", "run_first"), self.calls)
        self.assertFalse(self.base.exists())

    def test_bad_result_repairs_original_session(self):
        check.trial(self.root, self.root)
        self.assertIn(("follow_up", "same"), self.calls)
        self.assertIn(("finish", "task_fixture", "pass", "--first", "fail", "--repairs",
                       "1", "--run", "run_first", "--run", "run_second"), self.calls)

    def test_follow_up_must_resume(self):
        self.mode = "new_session"
        with self.assertRaisesRegex(restore.RestoreError, "不匹配"):
            check.trial(self.root, self.root)
        self.assertFalse(any(c[0] == "finish" and c[2] == "pass" for c in self.calls))
        self.assertTrue(self.base.exists())

    def test_out_of_scope_output_does_not_trigger_more_writes(self):
        self.mode = "outside"
        with self.assertRaisesRegex(restore.RestoreError, "超出文件范围"):
            check.trial(self.root, self.root)
        self.assertNotIn(("follow_up", "same"), self.calls)
        self.assertTrue((self.base / "sample/unknown").exists())

    def test_timeout_checks_instead_of_repeating(self):
        self.mode = "pending"
        with self.assertRaises(subprocess.TimeoutExpired):
            check.trial(self.root, self.root)
        self.assertIn(("list_runs",), self.calls)
        self.assertIn(("get_run", "run_first"), self.calls)
        self.assertEqual(sum(c[0] == "delegate" for c in self.calls), 1)
        self.assertFalse(any(c[0] == "finish" for c in self.calls))
        self.assertTrue(self.base.exists())

    def test_lost_reply_with_final_record_is_not_a_pass(self):
        self.mode = "interrupted"
        with self.assertRaises(subprocess.TimeoutExpired):
            check.trial(self.root, self.root)
        self.assertIn(("finish", "task_fixture", "blocked", "--first", "unknown",
                       "--repairs", "0", "--run", "run_first"), self.calls)
