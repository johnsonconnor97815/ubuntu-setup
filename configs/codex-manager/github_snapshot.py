"""Parse GitHub repository slugs and extract in-memory GitHub zipball snapshots."""

from __future__ import annotations

import io
import re
import stat
import zipfile
import zlib

__all__ = ["repository_slug", "snapshot_files"]

_OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?$")
_REPO_RE = re.compile(r"^[A-Za-z0-9._][A-Za-z0-9._-]*$")
_COMMIT_RE = re.compile(r"^[0-9a-f]{40}$")
_MAX_ARCHIVE_BYTES, _MAX_ENTRIES = 16 * 1024 * 1024, 1024
_MAX_FILE_BYTES, _MAX_TOTAL_BYTES = 4 * 1024 * 1024, 32 * 1024 * 1024
_MAX_PATH_LEN, _MAX_PATH_DEPTH = 1024, 64
_ZIP_ERRORS = (zipfile.BadZipFile, zipfile.LargeZipFile, RuntimeError, NotImplementedError, EOFError, OSError, zlib.error)


def repository_slug(value: str) -> str:
    """Return canonical 'owner/name' from a GitHub slug or URL."""
    if not isinstance(value, str) or not value or any(ch.isspace() or ord(ch) < 0x20 or ord(ch) == 0x7F or ch in "?#\\" for ch in value):
        raise ValueError("invalid repository slug")
    for prefix in ("https://github.com/", "git@github.com:"):
        if value.startswith(prefix):
            path = value.removeprefix(prefix)
            break
    else:
        path = value
    path = path[:-1] if path.endswith("/") else path
    parts = path.split("/")
    if len(parts) != 2:
        raise ValueError("invalid repository slug")
    owner, name = parts[0], parts[1].removesuffix(".git")
    if not _OWNER_RE.fullmatch(owner) or not _REPO_RE.fullmatch(name) or name in (".", ".."):
        raise ValueError("invalid repository slug")
    return f"{owner}/{name}"


def _parse_entry_path(raw_name: str) -> tuple[list[str], bool]:
    if (
        not raw_name
        or len(raw_name) > _MAX_PATH_LEN
        or "\\" in raw_name
        or raw_name.startswith("/")
        or any(ord(ch) < 0x20 or 0x7F <= ord(ch) <= 0x9F for ch in raw_name)
    ):
        raise ValueError("invalid archive path")
    is_dir = raw_name.endswith("/")
    parts = (raw_name[:-1] if is_dir else raw_name).split("/")
    if len(parts) > _MAX_PATH_DEPTH or any(part in ("", ".", "..", ".git") for part in parts):
        raise ValueError("invalid archive path")
    return parts, is_dir


def snapshot_files(data: bytes, commit: str) -> dict[str, bytes]:
    """Extract canonical relative POSIX file contents from an in-memory GitHub zipball."""
    if not isinstance(commit, str) or not _COMMIT_RE.fullmatch(commit):
        raise ValueError("invalid commit")
    if not isinstance(data, bytes) or not data or len(data) > _MAX_ARCHIVE_BYTES:
        raise ValueError("invalid archive data")

    files: dict[str, bytes] = {}
    dirs: set[str] = set()
    root: str | None = None
    total_bytes = 0

    try:
        with zipfile.ZipFile(io.BytesIO(data), "r") as zf:
            if zf.comment != commit.encode("ascii"):
                raise ValueError("invalid archive comment")
            infos = zf.infolist()
            if not infos or len(infos) > _MAX_ENTRIES:
                raise ValueError("invalid archive entry count")

            for info in infos:
                if info.flag_bits & 0x1:
                    raise ValueError("encrypted archive entry")
                parts, is_dir = _parse_entry_path(info.orig_filename)
                if root is None:
                    root = parts[0]
                elif parts[0] != root:
                    raise ValueError("multiple archive roots")

                file_type = stat.S_IFMT(info.external_attr >> 16)
                if is_dir:
                    if file_type not in (0, stat.S_IFDIR) or info.file_size != 0:
                        raise ValueError("invalid directory entry")
                    dirs.update("/".join(parts[1 : i + 1]) for i in range(1, len(parts)))
                    continue
                if len(parts) < 2 or file_type not in (0, stat.S_IFREG):
                    raise ValueError("invalid file entry")
                if info.file_size > _MAX_FILE_BYTES:
                    raise ValueError("archive file too large")

                rel_parts = parts[1:]
                rel_path = "/".join(rel_parts)
                if rel_path in files:
                    raise ValueError("duplicate file entry")
                dirs.update("/".join(rel_parts[:i]) for i in range(1, len(rel_parts)))

                with zf.open(info, "r") as stream:
                    content = stream.read(_MAX_FILE_BYTES + 1)
                if len(content) > _MAX_FILE_BYTES:
                    raise ValueError("archive file too large")
                total_bytes += len(content)
                if total_bytes > _MAX_TOTAL_BYTES:
                    raise ValueError("archive total size exceeded")
                files[rel_path] = content
    except ValueError:
        raise
    except _ZIP_ERRORS:
        raise ValueError("invalid zip archive") from None

    if not files:
        raise ValueError("archive contains no files")
    if files.keys() & dirs:
        raise ValueError("archive path conflict")
    return files
