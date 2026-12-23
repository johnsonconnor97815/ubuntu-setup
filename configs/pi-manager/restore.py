"""Preview or merge one section of the repository's Pi profile into a user file."""

import argparse
import codecs
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

from check import PROFILE, parse_profile, unique_object


FILES = {
    "shared": "settings.json",
    "cli": "keybindings.json",
    "desktop": "pi-desktop.json",
}
MODEL = {"defaultProvider", "defaultModel"}


class RestoreError(Exception):
    pass


def selected(profile, section, fields):
    patch = profile["cli"]["keybindings"] if section == "cli" else profile[section]
    if not fields:
        return patch
    names = set(fields)
    if section == "shared" and names & MODEL:
        names |= MODEL
    if names - patch.keys():
        raise RestoreError("所选项未在该方案分组中配置。")
    return {k: v for k, v in patch.items() if k in names}


def target(section, directory):
    if directory is None:
        if section == "desktop":
            base = os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config"
            directory = Path(base) / "pi-desktop"
        else:
            directory = Path(
                os.getenv("PI_CODING_AGENT_DIR") or Path.home() / ".pi/agent"
            )
    directory = directory.expanduser()
    if not directory.is_absolute() or directory.resolve() != directory:
        raise RestoreError("请核对目标目录，使用无软链的绝对路径。")
    return directory / FILES[section]


def snapshot(path):
    if path.parent.resolve() != path.parent:
        raise RestoreError("目标目录已变化。")
    if path.parent.exists() and path.parent.stat().st_uid != os.getuid():
        raise RestoreError("目标目录不属于当前用户。")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None, None
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_uid != os.getuid()
        or info.st_nlink != 1
    ):
        raise RestoreError("目标必须是当前用户独有的普通文件，拒绝软链或硬链接。")
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW), "rb") as stream:
        if not os.path.samestat(info, os.fstat(stream.fileno())):
            raise RestoreError("目标文件已变化。")
        return stream.read(), info


def unchanged(path, original):
    before, info = original
    content, current = snapshot(path)
    if info is None or current is None:
        return info is current
    # Reading an older file can update atime. It must not invalidate our own preview.
    return (
        os.path.samestat(info, current)
        and info.st_ctime_ns == current.st_ctime_ns
        and info.st_mtime_ns == current.st_mtime_ns
        and content == before
    )


def invalid_constant(_value):
    raise RestoreError("目标文件含有非标准 JSON 数值。")


def merge(before, patch):
    """Patch top-level JSON values, keeping even the spelling of unrelated numbers."""
    raw = before if before is not None else b"{}\n"
    text = raw.decode("utf-8-sig")
    current = json.loads(
        text, object_pairs_hook=unique_object, parse_constant=invalid_constant
    )
    if not isinstance(current, dict):
        raise RestoreError("目标 JSON 顶层必须为对象。")
    added = {k: v for k, v in patch.items() if k not in current}
    changed = [k for k in patch if k in current and patch[k] != current[k]]
    if not (added or changed):
        return before, added, changed

    # The document was parsed above. Use the JSON decoder to skip nested values
    # and escaped quotes, instead of finding keys with text replacement.
    decoder = json.JSONDecoder()
    pos = text.index("{") + 1
    edits = []
    for key in current:
        _, end = decoder.raw_decode(text, text.index('"', pos))
        start = text.index(":", end) + 1
        while text[start].isspace():
            start += 1
        _, pos = decoder.raw_decode(text, start)
        if key in changed:
            edits.append((start, pos, json.dumps(patch[key], ensure_ascii=False)))
    if added:
        newline = "\r\n" if "\r\n" in text else "\n"
        block = (
            json.dumps(added, ensure_ascii=False, indent=2)[1:-1]
            .rstrip()
            .replace("\n", newline)
        )
        if "\n" not in text[pos : text.rindex("}")]:
            block += newline
        edits.append((pos, pos, ("," if current else "") + block))
    for start, end, value in reversed(edits):
        text = text[:start] + value + text[end:]
    if json.loads(text, object_pairs_hook=unique_object) != {**current, **patch}:
        raise RestoreError("候选配置未通过合并校验。")
    encoding = "utf-8-sig" if raw.startswith(codecs.BOM_UTF8) else "utf-8"
    return text.encode(encoding), added, changed


def write_private(path, data, info):
    with path.open("xb") as stream:
        stream.write(data)
        stream.flush()
        if info is None:
            os.fchmod(stream.fileno(), 0o600)
        else:
            os.fchown(stream.fileno(), info.st_uid, info.st_gid)
            os.fchmod(stream.fileno(), stat.S_IMODE(info.st_mode))
        os.fsync(stream.fileno())
    if path.read_bytes() != data:
        raise RestoreError("写入校验未通过。")


def apply(path, original, candidate, source):
    before, info = original
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not unchanged(path, original):
        raise RestoreError("预览后目标已变化，未覆盖新内容。")
    with tempfile.TemporaryDirectory(
        prefix=".pi-manager-stage-", dir=path.parent
    ) as stage:
        if info is not None:
            # Publish only a verified backup. A short write must not look complete.
            saved = Path(stage) / "original"
            write_private(saved, before, info)
            backup = (
                Path(tempfile.mkdtemp(prefix=".pi-manager-backup-", dir=path.parent))
                / path.name
            )
            os.replace(saved, backup)
            print(f"原文件备份：{backup}", flush=True)
        staged = Path(stage) / path.name
        write_private(staged, candidate, info)
        if PROFILE.read_bytes() != source or not unchanged(path, original):
            raise RestoreError("方案或目标在写入前发生变化，未替换目标。")
        if info is None:
            os.link(staged, path)  # Do not overwrite a concurrently created file.
        else:
            os.replace(staged, path)
    if snapshot(path)[0] != candidate:
        raise RestoreError("目标已经写入，但复核不一致。请保留后续修改并核对备份。")


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("section", choices=FILES)
    parser.add_argument("--directory", type=Path, help="已核对的用户配置目录绝对路径")
    parser.add_argument(
        "--field", action="append", help="仅恢复指定字段或快捷键动作，可重复"
    )
    parser.add_argument(
        "--apply", action="store_true", help="备份已有文件，再写入差异项"
    )
    args = parser.parse_args()
    source = PROFILE.read_bytes()
    patch = selected(parse_profile(source.decode("utf-8")), args.section, args.field)
    if not patch:
        print("该分组为空，无需恢复。")
        return
    path = target(args.section, args.directory)
    original = snapshot(path)
    candidate, added, changed = merge(original[0], patch)
    print(f"目标：{path}")
    print("新增：", ", ".join(added) or "无")
    print("替换：", ", ".join(changed) or "无")
    if candidate == original[0]:
        print("已匹配，无需写入。")
    elif not args.apply:
        print("仅预览，未写入。")
    else:
        apply(path, original, candidate, source)
        print("已复核文件内容。客户端加载及功能仍需单独验证。")


if __name__ == "__main__":
    os.umask(0o077)
    try:
        main()
    except RestoreError as error:
        sys.exit(str(error))
    except (OSError, ValueError, RuntimeError) as error:
        sys.exit(
            f"恢复未完成（{type(error).__name__}）。请核对方案、文件格式、权限及已列出的备份。"
        )
