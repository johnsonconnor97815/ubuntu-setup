"""One login across three standalone manager modules, without live service access."""
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
MANAGERS = ["antigravity-manager", "codex-manager", "pi-manager"]


class MissingManagers(unittest.TestCase):
    def test_incomplete_checkout_gives_scoped_instructions_without_import(self):
        import tempfile
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "scripts/manager-recovery.py"
            script.parent.mkdir()
            shutil.copyfile(ROOT / "scripts/manager-recovery.py", script)
            for command in (["--help"], ["restore", "--apply"]):
                run = subprocess.run([sys.executable, "-IB", str(script), *command],
                                     capture_output=True, text=True)
                self.assertNotEqual(run.returncode, 0)
                self.assertIn("git submodule update --init --", run.stderr)
                self.assertNotIn("Traceback", run.stderr)
            # A checkout with no private modules must not produce an all-skipped green run.
            test = Path(tmp) / "tests/test_manager_recovery.py"
            test.parent.mkdir()
            shutil.copyfile(__file__, test)
            run = subprocess.run(
                [sys.executable, "-IB", "-m", "unittest", "discover", "-s", str(test.parent),
                 "-p", test.name, "-k", "ManagerRecovery"],
                cwd=test.parent, capture_output=True, text=True,
            )
            self.assertNotEqual(run.returncode, 0)
            self.assertIn("git submodule update --init --", run.stderr)


class ManagerRecovery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not all((ROOT / "modules" / name / "recovery_adapter.py").is_file() for name in MANAGERS):
            raise AssertionError("完整恢复验收需要 git submodule update --init -- " +
                                 " ".join("modules/" + name for name in MANAGERS))

    def test_common_bundle_is_identical(self):
        for name in MANAGERS:
            self.assertEqual((ROOT / "scripts/manager-recovery.py").read_bytes(),
                             (ROOT / "modules" / name / ".github/manager-recovery.py").read_bytes())
        for rel in [".github/recovery_matrix.py", "github_recovery.py", "recovery_core.py", "recovery_github.py", "recovery_setup.py",
                    "recovery_transaction.py", "recovery_writer.py", "recovery_apps.json", "tests/test_recovery_core.py", "tests/test_recovery_github.py",
                    "docs/github-recovery.md"]:
            with self.subTest(rel=rel):
                self.assertEqual(len({(ROOT / "modules" / name / rel).read_bytes() for name in MANAGERS}), 1)

    def test_trusted_login_defaults_are_two_distinct_public_ids(self):
        for name in MANAGERS:
            path = ROOT / "modules" / name / "recovery_apps.json"
            self.assertFalse(path.is_symlink())
            apps = json.loads(path.read_bytes())
            self.assertEqual(set(apps), {"restore", "backup"})
            self.assertNotEqual(apps["restore"], apps["backup"])
            for value in apps.values():
                self.assertRegex(value, r"^Iv[A-Za-z0-9.]{8,126}\Z")

    def test_whole_project_in_empty_home(self):
        try:
            import cryptography
        except ImportError:
            self.fail("完整恢复验收需要 cryptography，请按 docs/manager-modules.md 准备测试环境")
        program = """
import contextlib, io, runpy, sys
from unittest.mock import Mock, patch
from pathlib import Path
probe = runpy.run_path('scripts/check-manager-recovery.py')
host = probe['host']
host['preflight']()
memory = runpy.run_path('modules/codex-manager/tests/test_recovery_core.py')['Memory']()
memory.close = lambda: None
with probe['fresh_home']() as new, patch.object(host['cli'].GitHub, 'login') as device:
    import json
    defaults = json.loads((host['cli'].ROOT / 'recovery_apps.json').read_bytes())
    for role in ('restore', 'backup'):
        probe['device_login'](role, None)
        device.assert_called_with(defaults[role], role)
    assert not list(new.iterdir())

# A network failure or a successful write cannot count as a read-only denial.
service = Mock(owner='fixture')
service.read.return_value = None
for status in (None, 401, 404, 429):
    service._api.side_effect = probe['GitHubError']('simulated', status=status)
    try:
        probe['verify_read_only'](service)
    except probe['GitHubError']:
        pass
    else:
        raise AssertionError('wrong response accepted as a permission denial')
service._api.side_effect = probe['GitHubError']('simulated', status=403)
with contextlib.redirect_stdout(io.StringIO()):
    probe['verify_read_only'](service)
assert service._api.call_args.args[0] == 'PUT'
assert service._api.call_args.args[1].startswith('/repos/fixture/agent-recovery-check/contents/')
service._api.side_effect = None
service._api.return_value = {}
try:
    probe['verify_read_only'](service)
except RuntimeError:
    pass
else:
    raise AssertionError('a successful write was accepted')

with contextlib.redirect_stdout(io.StringIO()), probe['fresh_home']():
    try:
        probe['publish_fixtures'](service, {'codex-manager': Mock(key_id='0'*64)})
    except RuntimeError as exc:
        assert 'backup can read' in str(exc)
    else:
        raise AssertionError('accessible synthetic share was accepted')
    assert service._api.call_args.args[0] == 'GET'
    assert '/agent-key-vault/contents/agent-recovery-v2/agent-recovery-check/' in service._api.call_args.args[1]
    service.write.assert_not_called()
def call(action, *flags):
    stream = io.StringIO()
    with patch.object(sys, 'argv', ['script', action, '--apply', *flags]), \\
            patch.object(host['cli'], 'login', return_value=memory) as auth, \\
            contextlib.redirect_stdout(stream):
        assert host['main']() == 0
        assert auth.call_count == 1
    assert len(stream.getvalue().splitlines()) == 3 and probe['TOKEN'] not in stream.getvalue()
with probe['fresh_home']() as old:
    probe['seed'](old)
    last = old / probe['AGY']
    data = last.read_bytes()
    last.unlink()
    for flags in ([], ['--apply']):
        out, err = io.StringIO(), io.StringIO()
        with patch.object(sys, 'argv', ['script', 'setup', '--bootstrap-gh', *flags]), patch.object(
            host['cli'], 'login', return_value=memory
        ), contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            assert host['main']() == 1
        failure = json.loads(err.getvalue())
        assert failure['manager'] == 'antigravity-manager'
        assert failure['stage'] == 'preflight' and failure['published_managers'] == []
        assert not memory.remote and not out.getvalue()
    last.write_bytes(data)
    call('setup', '--bootstrap-gh')
    assert len(memory.remote)==9
assert not old.exists()
assert all(probe['TOKEN'].encode() not in value[0] for value in memory.remote.values())
with probe['fresh_home']() as new:
    assert not list(new.iterdir())
    call('restore')
    probe['verify'](new)
    call('restore')
    probe['verify'](new)
with probe['fresh_home']() as independent:
    for name in host['NAMES']:
        with host['adapter_for'](name) as adapter:
            main = runpy.run_path('modules/' + name + '/github_recovery.py')['main']
            out = io.StringIO()
            with patch.dict(main.__globals__, login=lambda args: memory), contextlib.redirect_stdout(out):
                assert main(['restore', '--apply']) == 0
            result = json.loads(out.getvalue())
            assert result['manager'] == name and result['applied'] is True
    probe['verify'](independent)
"""
        run = subprocess.run([sys.executable, "-IB", "-c", program], cwd=ROOT,
                             env={"PATH": os.environ["PATH"], "LANG": "C.UTF-8"},
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
