"""Offline unit tests for github_snapshot."""

from __future__ import annotations

import io
from pathlib import Path
import stat
import sys
import unittest
from unittest import mock
import warnings
import zipfile

with mock.patch.object(sys, "path", [str(Path(__file__).resolve().parents[1] / "configs/codex-manager"), *sys.path]):
    import github_snapshot
    from github_snapshot import repository_slug, snapshot_files

COMMIT = "0123456789abcdef" * 2 + "01234567"


def _make_zip(
    entries: list[tuple[str, bytes, int]],
    comment: bytes = COMMIT.encode("ascii"),
    compression: int = zipfile.ZIP_DEFLATED,
) -> bytes:
    buf = io.BytesIO()
    with warnings.catch_warnings():
        warnings.filterwarnings("ignore", message="Duplicate name:", category=UserWarning)
        with zipfile.ZipFile(buf, "w", compression=compression) as zf:
            zf.comment = comment
            for name, payload, mode in entries:
                info = zipfile.ZipInfo(name)
                info.external_attr = mode << 16
                zf.writestr(info, payload, compress_type=compression)
    return buf.getvalue()


def _make_encrypted_zip(name: str = "root/secret.txt", payload: bytes = b"x") -> bytes:
    raw = bytearray(_make_zip([(name, payload, 0)]))
    raw[raw.index(b"PK\x03\x04") + 6] |= 0x01
    raw[raw.index(b"PK\x01\x02") + 8] |= 0x01
    return bytes(raw)


class TestRepositorySlug(unittest.TestCase):
    def test_valid_slugs_and_urls(self) -> None:
        cases = [
            ("Octo-Cat/Hello_World.v2", "Octo-Cat/Hello_World.v2"),
            ("owner/repo.git", "owner/repo"),
            ("owner/repo/", "owner/repo"),
            ("owner/.github", "owner/.github"),
            ("https://github.com/Owner/Repo", "Owner/Repo"),
            ("https://github.com/Owner/Repo.git/", "Owner/Repo"),
            ("git@github.com:Owner/Repo", "Owner/Repo"),
            ("git@github.com:Owner/Repo.git", "Owner/Repo"),
        ]
        for raw, expected in cases:
            with self.subTest(raw=raw):
                self.assertEqual(repository_slug(raw), expected)

    def test_invalid_slugs_do_not_echo_input(self) -> None:
        bad = [
            "", " owner/repo", "owner/repo\n", "owner/re\x00po",
            "https://github.com/owner/repo?x=1", "https://github.com/owner/repo#frag",
            "https://user:secret@github.com/owner/repo", "https://github.com:443/owner/repo",
            "https://github.com/owner/repo/tree/main", "https://gitlab.com/owner/repo",
            "git@gitlab.com:owner/repo", "http://github.com/owner/repo",
            "./repo", "../repo", "owner/.", "owner/..", "owner/.git", "owner/..git",
            "-owner/repo", "owner/-repo", "owner\\repo", "owner//repo", "onlyowner",
        ]
        for raw in bad:
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError) as ctx:
                    repository_slug(raw)
                if raw:
                    self.assertNotIn(raw, str(ctx.exception))


class TestSnapshotFiles(unittest.TestCase):
    def test_public_surface(self) -> None:
        self.assertEqual(github_snapshot.__all__, ["repository_slug", "snapshot_files"])

    def test_valid_snapshot_modes_and_directories(self) -> None:
        archive = _make_zip([
            ("org-repo-abc/", b"", stat.S_IFDIR | 0o755),
            ("org-repo-abc/bin/", b"", 0),
            ("org-repo-abc/README.md", b"hello", 0),
            ("org-repo-abc/bin/run.sh", b"#!/bin/sh\n", 0o100755),
            ("org-repo-abc/src/app.py", b"x = 1\n", 0o100644),
        ])
        self.assertEqual(
            snapshot_files(archive, COMMIT),
            {"README.md": b"hello", "bin/run.sh": b"#!/bin/sh\n", "src/app.py": b"x = 1\n"},
        )

    def test_invalid_commit_comment_and_zip(self) -> None:
        valid = _make_zip([("root/a.txt", b"a", 0)])
        for bad_commit in ("", COMMIT.upper(), COMMIT[:-1], "g" * 40):
            with self.assertRaises(ValueError):
                snapshot_files(valid, bad_commit)
        bad_archives = (
            b"",
            b"not-a-zip",
            _make_zip([]),
            _make_zip([("root/", b"", stat.S_IFDIR | 0o755)]),
            _make_zip([("root/", b"", 0), ("root/empty/", b"", 0)]),
            _make_zip([("root/a.txt", b"a", 0)], comment=b"wrong"),
        )
        for bad_archive in bad_archives:
            with self.assertRaises(ValueError):
                snapshot_files(bad_archive, COMMIT)

    def test_rejects_bad_paths_modes_duplicates_and_conflicts(self) -> None:
        cases = [
            _make_zip([("r1/a.txt", b"a", 0), ("r2/b.txt", b"b", 0)]),
            _make_zip([("top.txt", b"a", 0)]),
            _make_zip([("/root/a.txt", b"a", 0)]),
            _make_zip([("root//a.txt", b"a", 0)]),
            _make_zip([("root/./a.txt", b"a", 0)]),
            _make_zip([("root/../a.txt", b"a", 0)]),
            _make_zip([("root\\a.txt", b"a", 0)]),
            _make_zip([("root/a\x1bb.txt", b"a", 0)]),
            _make_zip([("root/a\nb.txt", b"a", 0)]),
            _make_zip([("root/a@b.txt", b"a", 0)]).replace(b"root/a@b.txt", b"root/a\x00b.txt"),
            _make_zip([("@root/a.txt", b"a", 0)]).replace(b"@root/a.txt", b"\x00root/a.txt"),
            _make_zip([("root/.git/config", b"a", 0)]),
            _make_zip([("root/a.txt", b"1", 0), ("root/a.txt", b"2", 0)]),
            _make_zip([("root/link", b"target", stat.S_IFLNK | 0o777)]),
            _make_zip([("root/fifo", b"", stat.S_IFIFO | 0o600)]),
            _make_zip([("root/a", b"file", 0), ("root/a/b", b"child", 0)]),
            _make_zip([("root/a/", b"", stat.S_IFDIR | 0o755), ("root/a", b"file", 0)]),
            _make_encrypted_zip(),
        ]
        for idx, archive in enumerate(cases):
            with self.subTest(case=idx):
                with self.assertRaises(ValueError):
                    snapshot_files(archive, COMMIT)

    def test_corrupt_and_limits(self) -> None:
        raw = bytearray(_make_zip([("root/a.txt", b"payload-data", 0)], compression=zipfile.ZIP_STORED))
        raw[raw.index(b"payload-data")] ^= 0xFF
        with self.assertRaises(ValueError):
            snapshot_files(bytes(raw), COMMIT)

        with mock.patch.object(github_snapshot, "_MAX_ARCHIVE_BYTES", 32):
            with self.assertRaises(ValueError):
                snapshot_files(_make_zip([("root/a.txt", b"x", 0)]), COMMIT)
        with mock.patch.object(github_snapshot, "_MAX_ENTRIES", 2):
            with self.assertRaises(ValueError):
                snapshot_files(_make_zip([(f"root/f{i}", b"x", 0) for i in range(3)]), COMMIT)
        with mock.patch.object(github_snapshot, "_MAX_FILE_BYTES", 4):
            with self.assertRaises(ValueError):
                snapshot_files(_make_zip([("root/big", b"12345", 0)]), COMMIT)
        with mock.patch.object(github_snapshot, "_MAX_TOTAL_BYTES", 6):
            with self.assertRaises(ValueError):
                snapshot_files(_make_zip([("root/a", b"1234", 0), ("root/b", b"123", 0)]), COMMIT)
        with mock.patch.object(github_snapshot, "_MAX_PATH_LEN", 12):
            with self.assertRaises(ValueError):
                snapshot_files(_make_zip([("root/too_long.txt", b"x", 0)]), COMMIT)
        with mock.patch.object(github_snapshot, "_MAX_PATH_DEPTH", 3):
            with self.assertRaises(ValueError):
                snapshot_files(_make_zip([("root/a/b/c.txt", b"x", 0)]), COMMIT)


if __name__ == "__main__":
    unittest.main()
