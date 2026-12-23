import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from codex_antigravity import PLUGIN, TOOLS, available, check_config, execute


class AntigravityTests(unittest.TestCase):
    def setUp(self):
        self.cwd = Path("/repo")
        self.run = dict(cwd="/repo", run_id="run_1", session_id="original", state="completed")
        self.report = "[antigravity-mcp nonce] model: example | run: run_1\nresult"
        self.history = ("", {"runs": [self.run]})

    def test_only_enabled_and_trusted(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            for enabled, trust in [("false", "trusted"), ("true", "untrusted"), ("true", "trusted")]:
                (home / "config.toml").write_text(
                    f'[plugins."{PLUGIN}"]\nenabled = {enabled}\n[projects."/repo"]\ntrust_level = "{trust}"\n'
                )
                if enabled == "true" and trust == "trusted":
                    check_config(home, self.cwd)
                else:
                    with self.assertRaises(RuntimeError):
                        check_config(home, self.cwd)
                with self.assertRaises(RuntimeError):
                    check_config(home, Path("/other"))

    def test_check_server_identity(self):
        server = dict(name="antigravity", pluginId=PLUGIN, environmentId="local",
                      runtimeStatus="connected", tools=dict.fromkeys(TOOLS))
        self.assertTrue(available(server))
        for key in server:
            self.assertFalse(available({**server, key: {}}))

    def test_worktree_uses_main_trust_only_with_valid_registration(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp).resolve()
            main, tree = home / "main project", home / "linked tree"
            admin = main / ".git" / "worktrees" / "linked"
            admin.mkdir(parents=True)
            tree.mkdir()
            (admin / "HEAD").touch()
            (main / ".git" / "HEAD").touch()
            (admin / "commondir").write_text("../..\n")
            (admin / "gitdir").write_text(f"{tree}/.git\n")
            (tree / ".git").write_text(f"gitdir: {admin}\n")
            cfg = home / "config.toml"
            base = f'[plugins."{PLUGIN}"]\nenabled=true\n[projects."{main}"]\ntrust_level="trusted"\n'
            cfg.write_text(base)
            check_config(home, tree)
            self.assertEqual(cfg.read_text(), base)
            cfg.write_text(base + f'[projects."{tree}"]\ntrust_level="untrusted"\n')
            with self.assertRaises(RuntimeError):
                check_config(home, tree)
            cfg.write_text(base)
            other = home / "other"
            other.mkdir()
            (other / ".git").write_text((tree / ".git").read_text())
            with self.assertRaises(RuntimeError):
                check_config(home, other)
            (admin / "commondir").write_text("../..//..")
            with self.assertRaises(RuntimeError):
                check_config(home, tree)
            (admin / "commondir").write_text("../..")
            (tree / ".git").rename(tree / "pointer")
            (tree / ".git").symlink_to("pointer")
            with self.assertRaises(RuntimeError):
                check_config(home, tree)

    def test_delegate(self):
        call = Mock(side_effect=[(self.report, {}), self.history])
        result = execute(call, self.cwd, "delegate", None, "task")
        self.assertEqual(result["run"]["session_id"], "original")
        call.assert_any_call("delegate", cwd="/repo", prompt="task", write=True,
                             sandbox=True, background=False)

    def test_follow_up_requires_same_session_and_confirmation(self):
        for sid, resumed in [("other", True), ("original", False), ("original", True)]:
            after = dict(self.run, session_id=sid, resumed=resumed)
            call = Mock(side_effect=[self.history, (self.report, {}), ("", {"runs": [after]})])
            if resumed and sid == "original":
                self.assertEqual(execute(call, self.cwd, "follow_up", "original", "fix")["run"], after)
            else:
                with self.assertRaises(RuntimeError):
                    execute(call, self.cwd, "follow_up", "original", "fix")
            call.assert_any_call("follow_up", cwd="/repo", question="fix", session_id="original",
                                 write=True, sandbox=True, background=False)
            self.assertEqual(call.call_count, 3)

    def test_foreign_session_or_run_stops_before_action(self):
        for tool, identifier in (("follow_up", "original"), ("get_run", "run_1")):
            call = Mock(return_value=self.history)
            with self.assertRaises(RuntimeError):
                execute(call, Path("/elsewhere"), tool, identifier, "fix")
            call.assert_called_once_with("list_runs", cwd="/elsewhere", limit=200)

    def test_never_retry_after_ambiguous_result(self):
        for error in (TimeoutError(), ("No header\nrun: run_1", {})):
            call = Mock(side_effect=[error])
            with self.assertRaises((TimeoutError, RuntimeError)):
                execute(call, self.cwd, "delegate", None, "task")
            self.assertEqual(call.call_count, 1)

    def test_failed_or_running_is_not_complete(self):
        for state in ("failed", "running", "cancelled"):
            self.run["state"] = state
            call = Mock(side_effect=[(self.report, {}), self.history])
            with self.assertRaises(RuntimeError):
                execute(call, self.cwd, "delegate", None, "task")
            self.assertEqual(call.call_count, 2)


if __name__ == "__main__":
    unittest.main()
