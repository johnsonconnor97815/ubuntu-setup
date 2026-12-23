import importlib.util
import io
import os
from pathlib import Path
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from types import SimpleNamespace
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'skills/pi-reset/scripts/reset.py'
spec = importlib.util.spec_from_file_location('pi_reset', SCRIPT)
reset = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reset)


class PiResetTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.home = Path(temp.name).resolve()
        self.agent = self.home / '.pi/agent'
        self.lens = self.home / '.pi-lens'
        self.backup = self.home / '.local/state/pi-plugins-backup-20261222-200616-ABC123'
        self.targets = [self.agent, self.lens, self.backup]
        for path in self.targets:
            path.mkdir(parents=True)
        for name in ('auth.json', 'models.json', 'AGENTS.md', 'keybindings.json',
                     'sessions/project/a.jsonl', 'backups/settings.json', 'agent-board/db'):
            path = self.agent / name
            path.parent.mkdir(exist_ok=True, parents=True)
            path.write_text('secret-not-for-output')
        (self.agent / 'settings.json').write_text('{}')
        (self.backup / 'settings.json').write_text('{}')
        (self.backup / 'preserved.sha256').touch()
        # Never run against a real profile or depend on the test runner's Pi processes.
        uid = os.getuid()
        for context in (
            patch.dict(os.environ, {'HOME': str(self.home)}, clear=True),
            patch.object(reset.pwd, 'getpwuid', return_value=SimpleNamespace(pw_dir=str(self.home))),
            patch.object(reset, 'pi_processes', return_value=[]),
            patch.object(reset, 'mount_points', return_value=[]),
            patch.object(reset.os, 'getuid', return_value=uid),
            patch.object(reset.os, 'geteuid', return_value=uid),
        ):
            context.start()
            self.addCleanup(context.stop)
        if uid == 0:
            reset.os.getuid.return_value = reset.os.geteuid.return_value = 1000
            original = reset.metadata
            def owned(path):
                info = original(path)
                return info and SimpleNamespace(st_mode=info.st_mode, st_uid=1000)
            context = patch.object(reset, 'metadata', side_effect=owned)
            context.start()
            self.addCleanup(context.stop)

    def command(self, *args, expected=0):
        output = io.StringIO()
        with patch.object(sys, 'argv', ['pi-reset', *args]), redirect_stdout(output), redirect_stderr(output):
            code = reset.main()
        text = output.getvalue()
        self.assertEqual(code, expected, text)
        self.assertNotIn('secret-not-for-output', text)
        return text

    def test_preview_only(self):
        self.assertEqual((ROOT / 'pi-reset').resolve(), SCRIPT)
        self.assertTrue(os.access(ROOT / 'pi-reset', os.X_OK))
        before = list(self.home.rglob('*'))
        output = self.command()
        self.assertIn('Pi Desktop 也会失去此目录中的共享数据', output)
        self.assertEqual(before, list(self.home.rglob('*')))
        for path in self.targets:
            self.assertIn(str(path), output)

    def test_reset_is_scoped_and_idempotent(self):
        keep = ['.pi/bin/pi', '.pi/desktop/canvases/data', '.agents/skills/shared',
                '.config/pi-desktop/pi-desktop.json', '.config/pi-desktop/sdk/current.json',
                'repo/.pi/settings.json', 'repo/.pi-glla/goals', '.config/pi-desktop/sandbox-workspaces/a',
                '.local/state/pi-plugins-backup-personal/file']
        for name in keep:
            path = self.home / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('keep')
        (self.agent / 'extensions').symlink_to(self.home / 'repo')
        self.assertIn('重置完成', self.command('--apply'))
        self.assertFalse(any(path.exists() for path in self.targets))
        self.assertEqual(list(self.home.rglob(reset.STAGING + '*')), [])
        for name in keep:
            self.assertEqual((self.home / name).read_text(), 'keep')
        self.assertIn('没有待清理', self.command('--apply'))

    def test_managed_install_inside_profile_blocks_reset_before_staging(self):
        install = self.agent / 'install'
        install.mkdir()
        for marker in ('managed-install.json', 'current-version'):
            with self.subTest(marker=marker):
                path = install / marker
                path.write_text('secret-not-for-output')
                for args in ((), ('--apply',)):
                    output = self.command(*args, expected=1)
                    self.assertIn('Pi 托管安装', output)
                    self.assertNotIn('临时保存', output)
                    self.assertTrue(path.is_file())
                    self.assertTrue(all(p.is_dir() for p in self.targets))
                path.unlink()

    def test_busy_before_and_during_reset(self):
        reset.pi_processes.return_value = [42]
        self.assertIn('42', self.command())
        self.command('--apply', expected=1)
        reset.pi_processes.side_effect = [[], [123]]
        self.command('--apply', expected=1)
        self.assertTrue(all(path.is_dir() for path in self.targets))
        self.assertEqual((self.agent / 'auth.json').read_text(), 'secret-not-for-output')

    def test_no_overwrite_on_concurrent_recreation(self):
        def restart():
            if not self.agent.exists():
                self.agent.mkdir()
                (self.agent / 'new').touch()
            return []
        reset.pi_processes.side_effect = restart
        self.assertIn('人工核对', self.command('--apply', expected=1))
        self.assertTrue((self.agent / 'new').exists())
        self.assertEqual(len(list(self.home.rglob('auth.json'))), 1)
        self.assertIn('暂存目录', self.command('--apply', expected=1))

    def test_refuse_custom_paths_and_pi_session(self):
        for key in ['PI_CODING_AGENT_DIR', 'PI_CODING_AGENT_SESSION_DIR', 'PI_SESSION_FILE', 'HOME']:
            with self.subTest(key=key), patch.dict(os.environ, {key: str(self.home / 'repo')}):
                self.command('--apply', expected=1)
        (self.agent / 'settings.json').write_text('{"sessionDir":"/other"}')
        self.command('--apply', expected=1)
        self.assertTrue(all(path.exists() for path in self.targets))

    def test_utf8_bom_preserves_custom_session_guard(self):
        settings = self.agent / 'settings.json'
        settings.write_text('{"defaultModel":"example"}', encoding='utf-8-sig')
        self.assertIn('仅预览', self.command())
        settings.write_text('{"sessionDir":"/custom"}', encoding='utf-8-sig')
        self.assertIn('sessionDir', self.command('--apply', expected=1))
        self.assertTrue(all(path.exists() for path in self.targets))
        self.assertFalse(list(self.home.rglob(reset.STAGING + '*')))

    def test_reject_symlink_targets_and_parents(self):
        for path in [self.agent, self.agent.parent, self.lens, self.backup.parent]:
            with self.subTest(path=path):
                actual = self.home / 'elsewhere'
                path.rename(actual)
                path.symlink_to(actual)
                self.command('--apply', expected=1)
                self.assertTrue((self.agent / 'auth.json').exists())
                path.unlink()
                actual.rename(path)

    def test_refuse_mount_and_unidentified_backup(self):
        reset.mount_points.return_value = [self.agent / 'sessions']
        self.assertIn('挂载点', self.command('--apply', expected=1))
        reset.mount_points.return_value = []
        (self.backup / 'preserved.sha256').unlink()
        self.assertIn('无法确认', self.command('--apply', expected=1))
        self.assertTrue(all(path.exists() for path in self.targets))

    def test_purge_failure_does_not_report_success(self):
        with patch.object(reset.shutil, 'rmtree', side_effect=OSError('interrupted')):
            self.assertIn('永久删除阶段', self.command('--apply', expected=1))
        self.assertIn('暂存目录', self.command(expected=1))
