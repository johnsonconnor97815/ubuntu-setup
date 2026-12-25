"""Preview, save, or restore portable Codex preferences in config.toml."""

from __future__ import annotations

import argparse
import copy
import datetime as dt
import json
import math
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import tomllib
from typing import Any, NamedTuple


SCRIPT_DIR = Path(os.path.abspath(__file__)).parent
PROFILE_PATH = SCRIPT_DIR / "profile.json"
REPO_ROOT = (
    SCRIPT_DIR.parents[1]
    if SCRIPT_DIR.name == "codex-manager"
    and SCRIPT_DIR.parent.name == "configs"
    and len(SCRIPT_DIR.parents) >= 2
    else SCRIPT_DIR
)

CONCURRENCY_KEY = "agents.max_concurrent_threads_per_session"
LEGACY_CONCURRENCY_LEAF = "max_threads"
ALLOWED_KEYS: tuple[str, ...] = (
    "model",
    "model_reasoning_effort",
    "plan_mode_reasoning_effort",
    "model_reasoning_summary",
    "model_verbosity",
    "hide_agent_reasoning",
    "agents.default_subagent_model",
    "agents.default_subagent_reasoning_effort",
    CONCURRENCY_KEY,
)
ALLOWED_KEY_SET = frozenset(ALLOWED_KEYS)

MODEL_SUFFIXES = (
    "astra", "sol", "luna", "codex", "mini", "nano", "pro", "max",
    "spark", "turbo", "chat", "latest", "preview",
)
MODEL_RE = re.compile(
    r"\Agpt-(?:4o|[1-9]\d?(?:\.\d{1,2})?)"
    rf"(?:-(?:{'|'.join(MODEL_SUFFIXES)})){{0,2}}"
    r"(?:-20\d{2}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01]))?\Z"
)
EFFORTS = frozenset(("none", "minimal", "low", "medium", "high", "xhigh", "max", "ultra", "persistent"))
SUMMARIES = frozenset(("auto", "concise", "detailed", "none"))
VERBOSITIES = frozenset(("low", "medium", "high"))

_SCALAR_VALUE_RE = (
    r'(?:"(?:\\.|[^"\\\r\n])*"|\'[^\'\r\n]*\'|[^\s"\'{\[\]#]+(?:[ \t]+[^\s"\'{\[\]#]+)*)'
)
_TABLE_HEADER_RE = re.compile(r"(?m)^[ \t]*\[")
_AGENTS_HEADER_RE = re.compile(
    r'''(?m)^[ \t]*\[[ \t]*(?:agents|"agents"|'agents')[ \t]*\][ \t]*(?:#[^\r\n]*)?(?:\r?\n|\Z)'''
)
_MISSING, _INVALID = object(), object()


class SyncError(Exception):
    """Bounded user-facing error that never echoes secrets or unknown input."""


class FileState(NamedTuple):
    path: Path
    data: bytes | None
    info: os.stat_result | None


class _SafeArgumentParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        raise SyncError("参数无效，请使用 [diff|save|restore] [--field KEY] [--apply]。")


def is_valid_value(key: str, value: Any) -> bool:
    if key in ("model", "agents.default_subagent_model"):
        return type(value) is str and len(value) <= 64 and MODEL_RE.fullmatch(value) is not None
    if key in ("model_reasoning_effort", "plan_mode_reasoning_effort", "agents.default_subagent_reasoning_effort"):
        return type(value) is str and value in EFFORTS
    if key == "model_reasoning_summary":
        return type(value) is str and value in SUMMARIES
    if key == "model_verbosity":
        return type(value) is str and value in VERBOSITIES
    if key == "hide_agent_reasoning":
        return type(value) is bool
    if key == CONCURRENCY_KEY:
        return type(value) is int and 1 <= value <= 128
    return False


def strict_equal(left: Any, right: Any) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, dict):
        return left.keys() == right.keys() and all(strict_equal(left[k], right[k]) for k in left)
    if isinstance(left, list):
        return len(left) == len(right) and all(strict_equal(a, b) for a, b in zip(left, right))
    if isinstance(left, float):
        return (math.isnan(left) and math.isnan(right)) or left == right
    if isinstance(left, (dt.datetime, dt.time)):
        return (left.tzinfo is None) == (right.tzinfo is None) and left == right and left.utcoffset() == right.utcoffset()
    return left == right


def safe_path(path: Path, label: str = "路径") -> None:
    if not path.is_absolute() or ".." in path.parts or path == Path("/"):
        raise SyncError(f"{label}必须是明确的绝对路径。")
    for part in (path, *path.parents):
        try:
            info = part.lstat()
        except FileNotFoundError:
            continue
        except NotADirectoryError as exc:
            raise SyncError(f"{label}上级不是目录。") from exc
        if stat.S_ISLNK(info.st_mode):
            raise SyncError(f"{label}包含软链，已拒绝操作。")


def resolve_config_path() -> Path:
    raw = os.environ.get("CODEX_HOME")
    if raw:
        codex_dir = Path(raw)
        if not codex_dir.is_absolute():
            raise SyncError("CODEX_HOME 必须是无软链的绝对路径。")
    else:
        try:
            codex_dir = Path.home() / ".codex"
        except RuntimeError as exc:
            raise SyncError("无法确定用户主目录。") from exc
    config_path = codex_dir / "config.toml"
    safe_path(config_path, "目标配置路径")
    if config_path.is_relative_to(REPO_ROOT):
        raise SyncError("目标配置路径不能位于仓库目录内。")
    return config_path


def resolve_backup_root() -> Path:
    try:
        root = Path.home() / ".local" / "state" / "codex-manager"
    except RuntimeError as exc:
        raise SyncError("无法确定用户主目录，无法创建备份。") from exc
    safe_path(root, "备份目录")
    if root.is_relative_to(REPO_ROOT) or REPO_ROOT.is_relative_to(root):
        raise SyncError("备份目录不能位于仓库目录内。")
    return root


def snapshot(path: Path, label: str = "目标文件") -> FileState:
    safe_path(path, label)
    try:
        pinfo = path.parent.lstat()
    except FileNotFoundError:
        pinfo = None
    except NotADirectoryError as exc:
        raise SyncError(f"{label}上级不是目录。") from exc
    if pinfo is not None and (not stat.S_ISDIR(pinfo.st_mode) or pinfo.st_uid != os.getuid()):
        raise SyncError(f"{label}所在目录必须由当前用户拥有。")
    try:
        info = path.lstat()
    except FileNotFoundError:
        return FileState(path, None, None)
    except NotADirectoryError as exc:
        raise SyncError(f"{label}上级不是目录。") from exc
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_nlink != 1:
        raise SyncError(f"{label}必须是当前用户独有的普通文件，拒绝软链或硬链接。")

    flags = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_NONBLOCK", 0)
    try:
        fd = os.open(path, flags)
    except OSError as exc:
        raise SyncError(f"无法安全读取{label}，请核对文件类型与权限。") from exc
    with os.fdopen(fd, "rb") as stream:
        finfo = os.fstat(stream.fileno())
        if (
            not os.path.samestat(info, finfo)
            or not stat.S_ISREG(finfo.st_mode)
            or finfo.st_uid != os.getuid()
            or finfo.st_nlink != 1
        ):
            raise SyncError(f"{label}在读取期间发生变化或不符合安全要求。")
        return FileState(path, stream.read(), finfo)


def unchanged(original: FileState, label: str) -> bool:
    current = snapshot(original.path, label)
    if original.info is None or current.info is None:
        return original.info is current.info
    return (
        os.path.samestat(original.info, current.info)
        and original.info.st_ctime_ns == current.info.st_ctime_ns
        and original.info.st_mtime_ns == current.info.st_mtime_ns
        and current.data == original.data
    )


def ensure_private_dir(directory: Path, label: str, require_private: bool = False) -> None:
    safe_path(directory, label)
    missing: list[Path] = []
    probe = directory
    while not probe.exists() and probe.parent != probe:
        missing.append(probe)
        probe = probe.parent
    for part in reversed(missing):
        try:
            os.mkdir(part, 0o700)
        except FileExistsError:
            pass
    safe_path(directory, label)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise SyncError(f"{label}必须是当前用户拥有的目录。")
    if require_private and (stat.S_IMODE(info.st_mode) & 0o077):
        raise SyncError(f"{label}权限过宽，仅允许当前用户访问。")


def parse_profile(raw: bytes) -> dict[str, Any]:
    def unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise SyncError("配置方案存在重复键。")
            result[key] = value
        return result

    def bad_const(_val: str) -> Any:
        raise SyncError("配置方案包含非标准 JSON 数值。")

    try:
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique_object, parse_constant=bad_const)
    except SyncError:
        raise
    except (UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise SyncError("配置方案无法解析，请核对 JSON 格式。") from exc

    if not isinstance(data, dict) or set(data) != {"version", "settings"}:
        raise SyncError("配置方案顶层仅允许 version 和 settings。")
    if type(data["version"]) is not int or data["version"] != 1:
        raise SyncError("配置方案 version 必须为整数 1。")
    settings = data["settings"]
    if not isinstance(settings, dict):
        raise SyncError("配置方案 settings 必须为对象。")
    for key, value in settings.items():
        if key not in ALLOWED_KEY_SET:
            raise SyncError("配置方案包含同步工具不支持的字段。")
        if not is_valid_value(key, value):
            raise SyncError(f"配置方案中字段 {key} 的值不在同步工具支持范围内。")
    return data


def dump_profile(settings: dict[str, Any]) -> bytes:
    ordered = {key: settings[key] for key in ALLOWED_KEYS if key in settings}
    raw = (json.dumps({"version": 1, "settings": ordered}, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if not strict_equal(parse_profile(raw)["settings"], ordered):
        raise SyncError("候选配置方案未通过校验。")
    return raw


def parse_toml(raw: bytes) -> dict[str, Any]:
    if not raw:
        return {}
    try:
        return tomllib.loads(raw.decode("utf-8"))
    except (UnicodeError, tomllib.TOMLDecodeError) as exc:
        raise SyncError("本机 config.toml 无法解析，请在本机核对。") from exc


def extract_local_state(doc: dict[str, Any]) -> tuple[dict[str, Any], bool]:
    state: dict[str, Any] = {}
    agents = doc.get("agents")
    agents_is_dict = isinstance(agents, dict)
    has_legacy = agents_is_dict and LEGACY_CONCURRENCY_LEAF in agents
    for key in ALLOWED_KEYS:
        if "." not in key:
            val = doc.get(key, _MISSING)
        elif "agents" not in doc:
            val = _MISSING
        elif not agents_is_dict:
            val = _INVALID
        else:
            val = agents.get(key.split(".", 1)[1], _MISSING)
        state[key] = val if (val is _MISSING or val is _INVALID) else (val if is_valid_value(key, val) else _INVALID)
    return state, has_legacy


def _format_toml_value(value: Any) -> str:
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) is int:
        return str(value)
    if type(value) is str:
        return json.dumps(value, ensure_ascii=True)
    raise SyncError("待写入值类型不受支持。")


def _step_back(text: str, pos: int, floor: int) -> int:
    cur = pos
    while cur > floor:
        prev_nl = text.rfind("\n", floor, cur - 1)
        line_start = floor if prev_nl == -1 else prev_nl + 1
        stripped = text[line_start:cur].strip()
        if stripped == "" or stripped.startswith("#"):
            cur = line_start
        else:
            break
    return cur


def _matches_toml(candidate: str, expected: dict[str, Any]) -> bool:
    try:
        return strict_equal(tomllib.loads(candidate), expected)
    except tomllib.TOMLDecodeError:
        return False


def _replace_scalar(text: str, leaf: str, formatted: str, expected: dict[str, Any]) -> str | None:
    esc = re.escape(leaf)
    pattern = re.compile(
        rf'''(?m)^([ \t]*(?:{esc}|"{esc}"|'{esc}')[ \t]*=[ \t]*)({_SCALAR_VALUE_RE})([ \t]*(?:#[^\r\n]*)?)(\r?\n|\Z)'''
    )
    hits = [
        text[: m.start()] + m.group(1) + formatted + m.group(3) + m.group(4) + text[m.end() :]
        for m in pattern.finditer(text)
    ]
    valid = [c for c in hits if _matches_toml(c, expected)]
    return valid[0] if len(valid) == 1 else None


def _try_insert(text: str, positions: list[int], line: str, newline: str, expected: dict[str, Any]) -> str | None:
    seen: set[int] = set()
    for pos in positions:
        if pos in seen:
            continue
        seen.add(pos)
        prefix = newline if pos > 0 and not text[:pos].endswith("\n") else ""
        candidate = text[:pos] + prefix + line + newline + text[pos:]
        if _matches_toml(candidate, expected):
            return candidate
    return None


def _table_positions(text: str, floor: int) -> list[int]:
    positions: list[int] = []
    for match in _TABLE_HEADER_RE.finditer(text, floor):
        positions.extend((_step_back(text, match.start(), floor), match.start()))
    return positions


def _insert_agents_key(text: str, leaf: str, formatted: str, newline: str, expected: dict[str, Any]) -> str | None:
    line = f"{leaf} = {formatted}"
    for header in _AGENTS_HEADER_RE.finditer(text):
        body_start = header.end()
        positions = [*_table_positions(text, body_start), len(text), body_start]
        candidate = _try_insert(text, positions, line, newline, expected)
        if candidate is not None:
            return candidate
    sep = "" if (not text or text.endswith(newline + newline)) else (newline if text.endswith("\n") else newline + newline)
    candidate = f"{text}{sep}[agents]{newline}{line}{newline}"
    return candidate if _matches_toml(candidate, expected) else None


def build_toml_candidate(raw: bytes | None, updates: dict[str, Any]) -> bytes:
    base_raw = raw or b""
    current = parse_toml(base_raw)
    if not updates:
        return base_raw
    text = base_raw.decode("utf-8")
    newline = "\r\n" if "\r\n" in text else "\n"
    working = copy.deepcopy(current)

    for key in ALLOWED_KEYS:
        if key not in updates:
            continue
        value = updates[key]
        formatted = _format_toml_value(value)
        step_expected = copy.deepcopy(working)
        if "." not in key:
            existed = key in working
            step_expected[key] = value
            updated = (
                _replace_scalar(text, key, formatted, step_expected)
                if existed
                else _try_insert(
                    text,
                    [0] if not text else [len(text), *_table_positions(text, 0), 0],
                    f"{key} = {formatted}",
                    newline,
                    step_expected,
                )
            )
        else:
            leaf = key.split(".", 1)[1]
            if "agents" in step_expected and not isinstance(step_expected["agents"], dict):
                raise SyncError("同步工具暂不支持当前 agents 写法，未修改。")
            existed = isinstance(working.get("agents"), dict) and leaf in working["agents"]
            step_expected.setdefault("agents", {})[leaf] = value
            updated = (
                _replace_scalar(text, leaf, formatted, step_expected)
                if existed
                else _insert_agents_key(text, leaf, formatted, newline, step_expected)
            )
        if updated is None:
            raise SyncError(f"同步工具暂不支持此 config.toml 写法（{key}），未修改。")
        text, working = updated, step_expected

    candidate_bytes = text.encode("utf-8")
    if not strict_equal(parse_toml(candidate_bytes), working):
        raise SyncError("候选 config.toml 未通过语义校验，未写入。")
    return candidate_bytes


def _verify_file(state: FileState, expected: bytes, info: os.stat_result | None, err_msg: str) -> None:
    expected_mode = 0o600 if info is None else stat.S_IMODE(info.st_mode)
    if (
        state.data != expected
        or state.info is None
        or stat.S_IMODE(state.info.st_mode) != expected_mode
        or (info is not None and (state.info.st_uid != info.st_uid or state.info.st_gid != info.st_gid))
    ):
        raise SyncError(err_msg)


def _write_verified(directory: Path, prefix: str, data: bytes, info: os.stat_result | None, label: str) -> Path:
    fd, tmp_name = tempfile.mkstemp(prefix=prefix, dir=directory)
    staged = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
            if info is None:
                os.fchmod(stream.fileno(), 0o600)
            else:
                os.fchown(stream.fileno(), info.st_uid, info.st_gid)
                os.fchmod(stream.fileno(), stat.S_IMODE(info.st_mode))
        _verify_file(snapshot(staged, label), data, info, f"{label}校验失败，未修改目标。")
        return staged
    except BaseException:
        staged.unlink(missing_ok=True)
        raise


def create_backup(target: FileState, action: str) -> Path:
    assert target.data is not None and target.info is not None
    backup_root = resolve_backup_root()
    ensure_private_dir(backup_root, "备份根目录", require_private=True)
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S")
    run_dir: Path | None = None
    tmp_path: Path | None = None
    try:
        run_dir = Path(tempfile.mkdtemp(prefix=f"{action}-{stamp}-", dir=backup_root))
        tmp_path = _write_verified(run_dir, ".backup-", target.data, target.info, "备份文件")
        backup_path = run_dir / target.path.name
        os.replace(tmp_path, backup_path)
        tmp_path = None
        _verify_file(snapshot(backup_path, "备份文件"), target.data, target.info, "备份文件核对失败，未修改目标。")
        return backup_path
    except (SyncError, OSError) as exc:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        if run_dir is not None:
            try:
                run_dir.rmdir()
            except OSError:
                pass
        if isinstance(exc, SyncError):
            raise
        raise SyncError("创建原文件备份失败，未修改目标。") from exc


def apply_atomic(target: FileState, candidate: bytes, source: FileState, action: str) -> None:
    if not unchanged(source, "来源文件") or not unchanged(target, "目标文件"):
        raise SyncError("预览后来源或目标文件已变化，已中止写入。")
    if target.info is not None and target.data is not None:
        print(f"已备份原文件：{create_backup(target, action)}", flush=True)

    ensure_private_dir(target.path.parent, "目标目录")
    staged: Path | None = _write_verified(target.path.parent, ".codex-sync-", candidate, target.info, "暂存文件")
    try:
        if not unchanged(source, "来源文件") or not unchanged(target, "目标文件"):
            raise SyncError("写入前来源或目标文件发生变化，未替换目标。")
        if target.info is None:
            try:
                os.link(staged, target.path)
            except FileExistsError as exc:
                raise SyncError("写入前目标文件已新建，未覆盖新内容。") from exc
            staged.unlink()
        else:
            os.replace(staged, target.path)
        staged = None
    finally:
        if staged is not None:
            staged.unlink(missing_ok=True)
    _verify_file(snapshot(target.path, "目标文件"), candidate, target.info, "目标已写入但复核不一致，请核对文件及备份。")


def _fmt_keys(keys: list[str]) -> str:
    return ", ".join(keys) if keys else "无"


def execute(argv: list[str] | None = None) -> int:
    parser = _SafeArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", nargs="?", default="diff", choices=("diff", "save", "restore"))
    parser.add_argument("--field", action="append", help="指定同步字段，可重复")
    parser.add_argument("--apply", action="store_true", help="备份后应用变更")
    args = parser.parse_args(argv)
    if args.action == "diff" and args.apply:
        raise SyncError("diff 模式仅支持只读对比，不支持 --apply。")

    selected: list[str] = []
    for field in args.field or ():
        if field not in ALLOWED_KEY_SET:
            raise SyncError("包含同步工具不支持的字段，仅允许白名单内的配置项。")
        if field not in selected:
            selected.append(field)

    profile_file = snapshot(PROFILE_PATH, "配置方案")
    if profile_file.data is None:
        raise SyncError("缺少配置方案文件。")
    profile_settings = parse_profile(profile_file.data)["settings"]

    config_file = snapshot(resolve_config_path(), "本机配置")
    local_state, has_legacy = extract_local_state(parse_toml(config_file.data or b""))

    if args.action == "diff":
        fields = selected or list(ALLOWED_KEYS)
        diff, local_only, profile_only, matching, unsupported = [], [], [], [], []
        for key in fields:
            in_profile, local_val = key in profile_settings, local_state[key]
            if local_val is _INVALID:
                unsupported.append(key)
                (diff if in_profile else local_only).append(key)
            elif local_val is _MISSING:
                if in_profile:
                    profile_only.append(key)
            elif not in_profile:
                local_only.append(key)
            elif strict_equal(local_val, profile_settings[key]):
                matching.append(key)
            else:
                diff.append(key)
        print(f"双方不同：{_fmt_keys(diff)}")
        print(f"仅本机：{_fmt_keys(local_only)}")
        print(f"仅方案：{_fmt_keys(profile_only)}")
        print(f"一致：{_fmt_keys(matching)}")
        if unsupported:
            print(f"同步工具不支持的本机值：{_fmt_keys(unsupported)}")
        if has_legacy and CONCURRENCY_KEY in fields:
            print(f"旧键提示：本机存在 agents.{LEGACY_CONCURRENCY_LEAF}，涉及 {CONCURRENCY_KEY} 时需先人工处理。")
        return 0

    added, updated, matching = [], [], []
    if args.action == "save":
        if not selected:
            raise SyncError("save 必须至少指定一个 --field。")
        fields = selected
        if has_legacy and CONCURRENCY_KEY in fields:
            raise SyncError(f"本机存在旧键 agents.{LEGACY_CONCURRENCY_LEAF}，与 {CONCURRENCY_KEY} 冲突，请先人工处理。")
        missing = [k for k in fields if local_state[k] is _MISSING]
        if missing:
            raise SyncError(f"本机缺少所选字段：{_fmt_keys(missing)}，未修改方案。")
        invalid = [k for k in fields if local_state[k] is _INVALID]
        if invalid:
            raise SyncError(f"同步工具不支持所选本机字段的当前值：{_fmt_keys(invalid)}，未修改方案。")
        merged = dict(profile_settings)
        for key in fields:
            val = local_state[key]
            if key not in merged:
                added.append(key)
                merged[key] = val
            elif strict_equal(merged[key], val):
                matching.append(key)
            else:
                updated.append(key)
                merged[key] = val
        target_file, source_file, done_msg = profile_file, config_file, "已保存并复核配置方案。"
    else:
        if selected:
            missing = [k for k in selected if k not in profile_settings]
            if missing:
                raise SyncError(f"配置方案未包含所选字段：{_fmt_keys(missing)}。")
            fields = selected
        else:
            fields = [k for k in ALLOWED_KEYS if k in profile_settings]
            if not fields:
                print("配置方案为空，无需恢复。")
                return 0
        if has_legacy and CONCURRENCY_KEY in fields:
            raise SyncError(f"本机存在旧键 agents.{LEGACY_CONCURRENCY_LEAF}，与 {CONCURRENCY_KEY} 冲突，请先人工处理。")
        updates: dict[str, Any] = {}
        for key in fields:
            val, local_val = profile_settings[key], local_state[key]
            if local_val is _MISSING:
                added.append(key)
                updates[key] = val
            elif local_val is not _INVALID and strict_equal(local_val, val):
                matching.append(key)
            else:
                updated.append(key)
                updates[key] = val
        target_file, source_file, done_msg = config_file, profile_file, "已恢复并复核本机配置。"

    print(f"新增：{_fmt_keys(added)}")
    print(f"更新：{_fmt_keys(updated)}")
    print(f"一致：{_fmt_keys(matching)}")
    if not added and not updated:
        print("已匹配，无需写入。")
        return 0
    candidate = (
        dump_profile(merged)
        if args.action == "save"
        else build_toml_candidate(config_file.data, updates)
    )
    if not args.apply:
        print("仅预览，未写入。")
        return 0
    apply_atomic(target_file, candidate, source_file, args.action)
    print(done_msg)
    return 0


def main(argv: list[str] | None = None) -> int:
    os.umask(0o077)
    try:
        return execute(argv)
    except SyncError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except (OSError, ValueError, RuntimeError) as exc:
        print(f"执行未完成（{type(exc).__name__}），请核对路径、权限及文件状态。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
