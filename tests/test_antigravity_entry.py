from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANAGE_PY = ROOT / "modules" / "antigravity-manager" / "manage.py"
SWKIT = ROOT / "swkit"


def _is_ubuntu_non_root() -> bool:
    if sys.platform != "linux" or not hasattr(os, "geteuid") or os.geteuid() == 0:
        return False
    os_release = Path("/etc/os-release")
    if not os_release.is_file():
        return False
    text = os_release.read_text(encoding="utf-8", errors="ignore").lower()
    return "id=ubuntu" in text or 'id="ubuntu"' in text


_PRECONDITIONS_MET = (
    _is_ubuntu_non_root()
    and sys.version_info >= (3, 11)
    and MANAGE_PY.is_file()
)


@unittest.skipUnless(
    _PRECONDITIONS_MET,
    "Requires non-root Ubuntu Linux, Python >= 3.11, and modules/antigravity-manager/manage.py",
)
class TestAntigravityEntry(unittest.TestCase):
    def setUp(self) -> None:
        self._tmpdir = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmpdir.name)
        self.fake_home = self.tmp / "fake home"
        self.fake_bin = self.tmp / "fake bin"
        self.fake_home.mkdir(parents=True)
        self.fake_bin.mkdir(parents=True)

        fake_agy = self.fake_bin / "agy"
        fake_agy.write_text(
            '#!/bin/sh\nif [ "$1" = "--version" ]; then\n  echo "1.6.4"\n  exit 0\nfi\nexit 1\n',
            encoding="utf-8",
        )
        fake_agy.chmod(fake_agy.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)

        self.env = os.environ.copy()
        self.env["HOME"] = str(self.fake_home)
        self.env["XDG_CONFIG_HOME"] = str(self.fake_home / ".config")
        self.env["XDG_CACHE_HOME"] = str(self.fake_home / ".cache")
        self.env["XDG_STATE_HOME"] = str(self.fake_home / ".local" / "state")
        self.env["XDG_DATA_HOME"] = str(self.fake_home / ".local" / "share")
        self.env["PATH"] = f"{self.fake_bin}{os.pathsep}{self.env.get('PATH', '')}"

    def tearDown(self) -> None:
        self._tmpdir.cleanup()

    def _run_swkit(self, action: str, settings_file: Path) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [str(SWKIT), "antigravity", action, "--settings-file", str(settings_file), "--no-open"],
            cwd=ROOT,
            env=self.env,
            capture_output=True,
            text=True,
            check=False,
        )

    def test_plan_configure_and_idempotency(self) -> None:
        settings_dir = self.tmp / "space dir"
        settings_dir.mkdir(parents=True)
        settings_file = (settings_dir / "my settings.json").resolve()

        initial = {
            "modelProvider": "custom-provider",
            "verbosity": "high",
            "customNested": {
                "enabled": True,
                "tags": ["alpha", "beta"],
                "deep": {"threshold": 42},
            },
        }
        original_text = json.dumps(initial, indent=2) + "\n"
        settings_file.write_text(original_text, encoding="utf-8")

        plan_res = self._run_swkit("plan", settings_file)
        self.assertEqual(plan_res.returncode, 0, msg=plan_res.stderr)
        self.assertEqual(settings_file.read_text(encoding="utf-8"), original_text)

        cfg_res = self._run_swkit("configure", settings_file)
        self.assertEqual(cfg_res.returncode, 0, msg=cfg_res.stderr)
        updated = json.loads(settings_file.read_text(encoding="utf-8"))
        self.assertEqual(updated.get("verbosity"), "low")
        self.assertEqual(updated.get("modelProvider"), initial["modelProvider"])
        self.assertEqual(updated.get("customNested"), initial["customNested"])

        pinned_ns = settings_file.stat().st_mtime_ns - 10_000_000_000
        os.utime(settings_file, ns=(pinned_ns, pinned_ns))
        before_mtime_ns = settings_file.stat().st_mtime_ns

        repeat_res = self._run_swkit("configure", settings_file)
        self.assertEqual(repeat_res.returncode, 0, msg=repeat_res.stderr)
        self.assertEqual(settings_file.stat().st_mtime_ns, before_mtime_ns)

    def test_configure_rejects_malformed_json(self) -> None:
        settings_dir = self.tmp / "bad json dir"
        settings_dir.mkdir(parents=True)
        settings_file = (settings_dir / "broken settings.json").resolve()
        bad_content = '{"modelProvider": "custom-provider", "verbosity": "high",\n'
        settings_file.write_text(bad_content, encoding="utf-8")

        res = self._run_swkit("configure", settings_file)
        self.assertNotEqual(res.returncode, 0)
        self.assertEqual(settings_file.read_text(encoding="utf-8"), bad_content)


if __name__ == "__main__":
    unittest.main()
