"""Exercise only private fixtures, never a logged-in Pi installation."""

import codecs
import io
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch


KIT = Path(__file__).resolve().parents[1] / "configs/pi-manager"
with patch.object(sys, "path", [str(KIT), *sys.path]), patch.dict(sys.modules):
    import restore


class PiRestoreTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.agent = self.root / "agent"
        self.desktop = self.root / "config/pi-desktop"
        self.settings = self.agent / "settings.json"
        self.profile = self.root / "profile.json"
        self.data = {
            "version": 1,
            "shared": {"defaultProvider": "provider-X", "defaultModel": "model-X"},
            "extensions": ["npm:example@1.0.0"],
            "cli": {"keybindings": {"app.session.new": "ctrl+n", "app.exit": []}},
            "desktop": {"language": "zh", "theme": "dark"},
        }
        self.profile.write_text(json.dumps(self.data))
        env = {
            "HOME": str(self.root),
            "PI_CODING_AGENT_DIR": str(self.agent),
            "XDG_CONFIG_HOME": str(self.desktop.parent),
        }
        for ctx in (
            patch.dict(os.environ, env, clear=True),
            patch.object(restore, "PROFILE", self.profile),
        ):
            ctx.start()
            self.addCleanup(ctx.stop)

    def invoke(self, *args):
        out = io.StringIO()
        with patch.object(sys, "argv", ["restore.py", *args]), redirect_stdout(out):
            restore.main()
        return out.getvalue()

    def backups(self, path):
        return list(path.parent.glob(".pi-manager-backup-*/" + path.name))

    def test_preview_conflict_apply_and_repeat(self):
        self.agent.mkdir()
        untouched = (
            b'"custom":{"defaultModel":"keep","n":1.2300,"private":"never-print"}'
        )
        old = (
            codecs.BOM_UTF8
            + b"{\r\n  "
            + untouched
            + b',\r\n  "defaultModel":"model-Y"\r\n}\r\n'
        )
        self.settings.write_bytes(old)
        self.settings.chmod(0o640)
        preview = self.invoke("shared")
        self.assertIn("替换： defaultModel", preview)
        self.assertIn("新增： defaultProvider", preview)
        self.assertNotIn("never-print", preview)
        self.assertEqual(self.settings.read_bytes(), old)
        self.assertEqual(self.backups(self.settings), [])
        # A read can update access time without changing any settings.
        os.utime(self.settings, (1, 1))
        out = self.invoke("shared", "--apply")
        self.assertNotIn("never-print", out)
        actual = self.settings.read_bytes()
        self.assertIn(untouched, actual)
        self.assertTrue(actual.startswith(codecs.BOM_UTF8))
        self.assertNotIn(b"\n", actual.replace(b"\r\n", b""))
        self.assertEqual(json.loads(actual), {**json.loads(old), **self.data["shared"]})
        (backup,) = self.backups(self.settings)
        self.assertEqual(backup.read_bytes(), old)
        self.assertEqual(stat.S_IMODE(backup.parent.stat().st_mode), 0o700)
        for path in (backup, self.settings):
            self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o640)
            self.assertEqual(path.stat().st_uid, os.getuid())
        info = self.settings.stat()
        self.assertIn("无需写入", self.invoke("shared", "--apply"))
        self.assertTrue(os.path.samestat(info, self.settings.stat()))
        self.assertEqual(info.st_mtime_ns, self.settings.stat().st_mtime_ns)
        self.assertEqual(self.backups(self.settings), [backup])
        self.assertEqual(json.loads(self.profile.read_bytes()), self.data)

    def test_selected_fields_and_separate_targets(self):
        self.data["shared"]["defaultThinkingLevel"] = "high"
        self.profile.write_text(json.dumps(self.data))
        self.assertIn("仅预览", self.invoke("shared"))
        self.assertFalse(self.agent.exists())
        self.invoke("shared", "--field", "defaultModel", "--apply")
        self.assertEqual(
            json.loads(self.settings.read_bytes()),
            {"defaultModel": "model-X", "defaultProvider": "provider-X"},
        )
        self.assertEqual(stat.S_IMODE(self.settings.stat().st_mode), 0o600)
        self.assertEqual(self.backups(self.settings), [])
        keys = self.agent / "keybindings.json"
        keys.write_text('{"app.exit":"ctrl+d","app.session.tree":"ctrl+t"}')
        self.invoke("cli", "--apply")
        self.assertEqual(
            json.loads(keys.read_bytes()),
            {"app.exit": [], "app.session.tree": "ctrl+t", "app.session.new": "ctrl+n"},
        )
        self.assertFalse(self.desktop.exists())
        self.desktop.mkdir(parents=True)
        desktop = self.desktop / "pi-desktop.json"
        desktop.write_text(
            '{"language":"en","theme":"system","recentProjects":["keep"]}'
        )
        self.invoke("desktop", "--field", "language", "--apply")
        self.assertEqual(
            json.loads(desktop.read_bytes()),
            {"language": "zh", "theme": "system", "recentProjects": ["keep"]},
        )
        self.assertEqual(len(self.backups(desktop)), 1)

    def test_empty_sections_do_not_create_files_or_directories(self):
        self.data.update(shared={}, cli={"keybindings": {}}, desktop={})
        self.profile.write_text(json.dumps(self.data))
        for section in ("shared", "cli", "desktop"):
            self.assertIn("为空", self.invoke(section, "--apply"))
        self.assertEqual(list(self.root.iterdir()), [self.profile])

    def test_invalid_input_is_never_replaced(self):
        self.agent.mkdir()
        for raw in ("[]", '{"a":1,"a":2}', '{"a":NaN}', "{", ""):
            with self.subTest(raw=raw):
                self.settings.write_text(raw)
                with self.assertRaises((ValueError, restore.RestoreError)):
                    self.invoke("shared", "--apply")
                self.assertEqual(self.settings.read_text(), raw)
        self.assertEqual(self.backups(self.settings), [])

    def test_links_and_unknown_fields_are_refused(self):
        self.agent.mkdir()
        external = self.root / "external"
        external.write_text("{}")
        self.settings.symlink_to(external)
        with self.assertRaises(restore.RestoreError):
            self.invoke("shared", "--apply")
        self.assertEqual(external.read_text(), "{}")
        self.settings.unlink()
        self.settings.hardlink_to(external)
        with self.assertRaises(restore.RestoreError):
            self.invoke("shared", "--apply")
        self.assertTrue(self.settings.samefile(external))
        self.assertEqual(external.read_text(), "{}")
        self.assertEqual(self.backups(self.settings), [])
        alias = self.root / "alias"
        alias.symlink_to(self.agent)
        with self.assertRaises(restore.RestoreError):
            self.invoke("cli", "--directory", str(alias), "--apply")
        with self.assertRaises(restore.RestoreError):
            self.invoke("desktop", "--field", "unknown", "--apply")
        self.assertFalse(self.desktop.exists())

    def test_backup_failure_keeps_original(self):
        self.agent.mkdir()
        self.settings.write_text('{"defaultModel":"model-Y"}')

        def disk_full(path, data, info):
            path.write_bytes(data[:2])
            raise OSError("full")

        with patch.object(restore, "write_private", side_effect=disk_full):
            with self.assertRaises(OSError):
                self.invoke("shared", "--apply")
        self.assertEqual(self.settings.read_text(), '{"defaultModel":"model-Y"}')
        self.assertEqual(list(self.agent.iterdir()), [self.settings])

    def test_candidate_failure_keeps_verified_backup_and_original(self):
        self.agent.mkdir()
        original = b'{"defaultModel":"model-Y"}'
        self.settings.write_bytes(original)
        write = restore.write_private

        def fail_candidate(path, data, info):
            if data != original:
                path.write_bytes(data[:2])
                raise OSError("full")
            write(path, data, info)

        with patch.object(restore, "write_private", side_effect=fail_candidate):
            with self.assertRaises(OSError):
                self.invoke("shared", "--apply")
        self.assertEqual(self.settings.read_bytes(), original)
        (backup,) = self.backups(self.settings)
        self.assertEqual(backup.read_bytes(), original)
        self.assertFalse(list(self.agent.glob(".pi-manager-stage-*")))

    def test_new_file_created_during_restore_is_not_replaced(self):
        link = os.link

        def concurrent_create(staged, path):
            path.write_text('{"later":"keep"}')
            link(staged, path)

        with patch.object(restore.os, "link", side_effect=concurrent_create):
            with self.assertRaises(FileExistsError):
                self.invoke("shared", "--apply")
        self.assertEqual(self.settings.read_text(), '{"later":"keep"}')
        self.assertEqual(list(self.agent.iterdir()), [self.settings])

    def test_target_or_profile_changed_after_backup(self):
        self.agent.mkdir()
        write = restore.write_private
        for target in (self.settings, self.profile):
            with self.subTest(target=target):
                self.settings.write_text("{}")
                self.profile.write_text(json.dumps(self.data))

                def concurrent_change(*args):
                    write(*args)
                    target.write_text('{"later":"keep"}')

                with patch.object(
                    restore, "write_private", side_effect=concurrent_change
                ):
                    with self.assertRaises(restore.RestoreError):
                        self.invoke("shared", "--apply")
                self.assertEqual(target.read_text(), '{"later":"keep"}')
                if target == self.profile:
                    self.assertEqual(self.settings.read_text(), "{}")
                self.assertFalse(list(self.agent.glob(".pi-manager-stage-*")))
