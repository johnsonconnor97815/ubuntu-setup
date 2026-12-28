"""Offline tests for the private backup path. No production account or remote."""
from contextlib import redirect_stdout
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

if sys.version_info < (3, 11):
    raise unittest.SkipTest("Codex private sync requires Python 3.11+")

import tomllib

ROOT = Path(__file__).resolve().parents[1]
with mock.patch.object(sys, "path", [str(ROOT / "configs/codex-manager"), *sys.path]):
    import save_github as save

BEGIN = "<!-- BEGIN CODEX AUTOMATIC MODEL ROUTING v1 -->\n"
END = "<!-- END CODEX AUTOMATIC MODEL ROUTING v1 -->\n"
RULE = "- delegate 只用内置文件工具\n"
SLUG = "example/profile"
URL = "https://github.com/" + SLUG + ".git"


class PrivateSaveTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "user"
        self.codex = self.home / "custom"
        self.codex.mkdir(parents=True)
        (self.codex / "config.toml").write_text('model = "sample"\n')
        self.enterContext(mock.patch.dict(os.environ, HOME=str(self.home), CODEX_HOME=str(self.codex),
                                          GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull))
        self.old = {f"profile/{name}": b"fixture" for name in save.restore.REQUIRED}
        self.old[save.RULES] = (BEGIN + "- base\n" + RULE + END).encode()
        self.old["profile/user-skills/local/SKILL.md"] = b"# Local"
        self.old.update(dict.fromkeys(save.restore.MODULES, b"fixture"))
        for helper in save.restore.HELPERS:
            self.old[helper] = b"reviewed"
            local = self.home / ".local/bin" / Path(helper).name
            local.parent.mkdir(parents=True, exist_ok=True)
            local.write_bytes(b"local")
        self.old[save.PROFILE] = save.encode({
            "schema": 1, "created_utc": "2026-01-01T00:00:00+00:00", "project_trust_count": 5,
            "omitted_managed_or_unsupported": [],
            "sha256": {k[8:]: save.digest(v) for k, v in self.old.items() if k.startswith("profile/")},
        })
        self.local = ("Personal\n" + BEGIN + "- base\n" + END).encode()
        self.export = {k: v for k, v in self.old.items() if k.startswith("profile/")}
        self.export[save.RULES] = self.local
        pins = {names: hashlib.sha256(b"".join(hashlib.sha256(self.old[k]).digest()
                                                for k in names)).hexdigest() for names in save.restore.PINS}
        self.enterContext(mock.patch.object(save.restore, "PINS", pins))
        self.out = self.enterContext(redirect_stdout(io.StringIO()))

    def assemble(self, old=None):
        return save.assemble(old or self.old, dict(self.export), self.home, self.codex, "0.1.0")

    def test_default_routing_and_scoped_exceptions(self):
        role = tomllib.loads((ROOT / ".codex/agents/codex-manager.toml").read_text())
        skill = (ROOT / ".agents/skills/codex-sync/SKILL.md").read_text()
        for text in [role["developer_instructions"], skill, (ROOT / "AGENTS.md").read_text()]:
            self.assertIn("同步 Codex 配置", text)
            self.assertIn("私人仓库", text)
            self.assertIn("save_github.py --prepare", text)
            self.assertNotIn("未指定同步方向时只比较", text)
        self.assertIn("只预览", skill)
        self.assertIn("--verify", skill)
        self.assertIn("sync.py diff", skill)
        self.assertIn("restore_github.py", skill)
        prompt = (ROOT / "skills/codex-sync/agents/openai.yaml").read_text().split("default_prompt:")[-1]
        self.assertIn("私人仓库", prompt)
        self.assertNotIn("暂不写入", prompt)

    def test_discovery_requires_unique_paired_checkout(self):
        with self.assertRaises(save.Error):
            save.discover(self.root)
        for name in ("one", "two"):
            folder = self.root / name
            folder.mkdir()
            save.git(folder, "init", "--quiet")
            save.git(folder, "remote", "add", "origin", URL)
            for key in (save.PROFILE, save.MACHINE, *save.restore.MODULES):
                (folder / key).parent.mkdir(exist_ok=True)
                (folder / key).touch()
            if name == "one":
                self.assertEqual(save.discover(self.root), SLUG)
        with self.assertRaises(save.Error):
            save.discover(self.root)

    def test_wrong_owner_visibility_permissions_and_archive_block_before_download(self):
        meta = dict(private=True, visibility="private", full_name=SLUG, archived=False,
                    owner={"login": "example"}, permissions={"push": True}, default_branch="trunk")
        for patch in [dict(private=False), dict(visibility="public"), dict(archived=True),
                      dict(permissions={"push": False}), dict(owner={"login": "another"}),
                      dict(full_name="another/other")]:
            with self.subTest(patch=patch), mock.patch.object(save.restore, "github",
                    side_effect=[meta | patch, {"login": "example"}]), mock.patch.object(
                    save.restore, "download") as dl, self.assertRaises(save.Error):
                save.private_head(SLUG)
            dl.assert_not_called()

    def test_exact_overlay_and_portable_rule_do_not_overwrite_one_another(self):
        files = self.assemble()
        self.assertEqual(files["machine/codex/AGENTS.md"], self.local)
        self.assertEqual(files[save.RULES], b"Personal\n" + self.old[save.RULES])
        self.assertEqual(files["machine/helpers/codex-antigravity"], b"local")
        self.assertEqual(files[save.restore.HELPERS[0]], b"reviewed")
        self.assertEqual(files["profile/antigravity.json"], self.old["profile/antigravity.json"])
        self.assertIn("profile/user-skills/local/SKILL.md", json.loads(files[save.MACHINE])["sha256"])
        self.assertNotIn("project_trust_count", json.loads(files[save.PROFILE]))
        self.export[save.PROFILE] = save.encode(dict(json.loads(files[save.PROFILE]),
            created_utc="2026-01-02T00:00:00+00:00", project_trust_count=40))
        self.assertEqual(self.assemble(files), files)
        files["machine/codex/AGENTS.md"] += b"changed"
        with self.assertRaises(save.Error):
            save.validate_machine(files)

    def test_no_replacement_with_unreviewed_or_missing_data(self):
        with self.assertRaises(save.Error):
            save.portable_rules(self.old[save.RULES], (BEGIN + "different\n" + END).encode())
        self.export.pop("profile/user-skills/local/SKILL.md")
        with self.assertRaises(save.Error):
            self.assemble()
        self.old["sync.py"] = b"unreviewed"
        with mock.patch.object(save.restore, "runner") as runner, self.assertRaises(save.Error):
            save.snapshot(self.old, self.home, self.codex, self.root / "sandbox")
        runner.assert_not_called()

    def test_credentials_and_session_paths_block_without_echo(self):
        for path, data in [("machine/codex/AGENTS.md", b'API_KEY="sentinel"'),
                           ("profile/user-skills/foo/sessions/one.md", b"sentinel"),
                           ("profile/user-skills/foo/auth.json", b"sentinel"),
                           ("machine/extensions.json", b'https://x:sentinel@example.org'),
                           ("profile/service-setup.json", b'{"password": "sentinel"}'),
                           ("profile/config.toml", b'/home/sentinel/private')]:
            with self.subTest(path=path), self.assertRaises(save.Error) as caught:
                save.screened({path: data}, self.home, self.codex)
            self.assertNotIn("sentinel", str(caught.exception))

    def test_stage_review_preserves_unrelated_files_and_checks_modes(self):
        base_dir = self.root / "base"
        base_dir.mkdir()
        save.git(base_dir, "init", "-q", "-b", "trunk")
        (base_dir / "README").write_bytes(b"unrelated\n")
        save.git(base_dir, "add", "--", "README")
        save.git(base_dir, "-c", "user.email=test@example.invalid", "-c", "user.name=Test",
                 "commit", "-qm", "base")
        base = save.git(base_dir, "rev-parse", "HEAD").decode().strip()
        real_run = save.run

        def command(*args, **kwargs):
            if args[0] != "gh":
                return real_run(*args, **kwargs)
            self.assertEqual(args[1:4], ("repo", "clone", "github.com/" + SLUG))
            clone = Path(args[4])
            real_run("git", "clone", "-q", str(base_dir), str(clone))
            save.git(clone, "remote", "set-url", "origin", URL)
            return b""

        changes = {"machine/codex/AGENTS.md": self.local, "machine/manifest.json": save.encode(
                   {"created_utc": "2026-01-01T00:00:00+00:00"})}
        self.enterContext(mock.patch.object(save, "run", side_effect=command))
        self.enterContext(mock.patch.object(tempfile, "tempdir", str(self.root)))
        folder = save.prepare(SLUG, "trunk", base, changes)
        self.assertEqual(save.git(folder, "rev-parse", "HEAD").decode().strip(), base)
        self.assertEqual((folder / "README").read_bytes(), b"unrelated\n")
        changed_time = dict(changes, **{save.MACHINE: save.encode({"created_utc": "2026-05-01T00:00:00+00:00"})})
        save.check_stage(folder, SLUG, "trunk", base, changed_time)
        with self.assertRaises(save.Error):
            save.check_stage(folder, SLUG, "trunk", "f" * 40, changes)
        save.git(folder, "update-index", "--chmod=+x", "machine/codex/AGENTS.md")
        with self.assertRaises(save.Error):
            save.check_stage(folder, SLUG, "trunk", base, changes)
        save.git(folder, "update-index", "--chmod=-x", "machine/codex/AGENTS.md")
        (folder / "README").write_text("user changes\n")
        save.git(folder, "add", "README")
        with self.assertRaises(save.Error):
            save.check_stage(folder, SLUG, "trunk", base, changes)
        self.assertEqual((folder / "README").read_text(), "user changes\n")

    def test_omitted_managed_and_empty_ok_but_missing_user_resource_stops(self):
        empty = self.home / ".agents/skills/empty"
        empty.mkdir(parents=True)
        self.export[save.PROFILE] = save.encode(dict(json.loads(self.old[save.PROFILE]),
            omitted_managed_or_unsupported=["user-skills/synced", "codex/skills/.system", "user-skills/empty"]))
        self.assemble()
        (empty / "not-exported.bin").write_bytes(b"unknown")
        with self.assertRaisesRegex(save.Error, "Skill"):
            self.assemble()

    def test_preview_never_stages_and_remote_must_match(self):
        files = self.assemble()
        base = "a" * 40
        remote = self.enterContext(mock.patch.object(save, "private_head", return_value=("main", base, self.old)))
        self.enterContext(mock.patch.object(save, "snapshot", return_value=files))
        stage = self.enterContext(mock.patch.object(save, "prepare"))
        save.save(SLUG)
        with self.assertRaises(save.Error):
            save.save(SLUG, verify=base)
        remote.return_value = ("main", base, files)
        save.save(SLUG, stage=True)
        save.save(SLUG, verify=base)
        with self.assertRaises(save.Error):
            save.save(SLUG, verify="0" * 40)
        stage.assert_not_called()
        self.assertIn("无需提交", self.out.getvalue())
