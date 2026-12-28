"""Preview or stage a private Codex snapshot. Only the main session publishes it."""
from __future__ import annotations

import argparse
from contextlib import redirect_stdout
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

sys.path.insert(0, str(Path(__file__).resolve().parent))
import restore_github as restore
from github_snapshot import repository_slug
from machine_inventory import inventory

Error = restore.RestoreError
RULES = "profile/codex/AGENTS.md"
PROFILE = "profile/manifest.json"
MACHINE = "machine/manifest.json"
LIMIT = "只用内置文件工具"
EXECUTABLE = {"machine/helpers/codex-antigravity", "machine/helpers/codex-routing-metrics",
              "machine/antigravity/agy-local", *restore.HELPERS}
PRIVATE = re.compile(
    rb"""(?ix)
    /(?:home|Users|tmp)/[^\s/]+/|[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}
    |https?://[^/\s"']+@|[?&](?:key|access_token|signature|secret|token)=
    |-----BEGIN[ ][A-Z0-9\ ]*PRIVATE[ ]KEY-----|\bbearer[ \t]+[\w.-]{12,}
    |\b(?:sk-|gh[pousr]_|github_pat_|xox[a-z]-|ya29\.|AIza)[\w.-]{12,}
    |\bAKIA[A-Z0-9]{16}\b|\beyJ[\w-]{7,}\.[\w-]{10,}\.[\w-]{8,}
    |\b(?:[\w-]*[_-])?(?:api[_-]?key|token|password|passwd|secret|authorization|cookie|session[_-]?id)
    ["']?\s*[:=]\s*(?:["'][^\s"',}\]]+|[\w.+/-]+(?:\s|$))
    """
)
EXCLUDED = re.compile(
    r"(?i)(?:^|[/._-])(?:auth|credentials?|secrets?|tokens?|sessions?|archived_sessions|"
    r"history|logs?|memories|sqlite|cache|env)(?:[/._-]|$)|\.(?:pem|key|jsonl)$"
)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def encode(obj):
    return (json.dumps(obj, indent=2, ensure_ascii=False) + "\n").encode()


def run(*args, cwd=None, env=None):
    result = subprocess.run(args, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
                            capture_output=True, timeout=120)
    if result.returncode:
        raise Error(f"{args[0]} 执行失败，退出码 {result.returncode}。请核对本机依赖和访问权限。")
    return result.stdout


def origin(folder):
    url = run("git", "remote", "get-url", "origin", cwd=folder).decode().strip()
    if not url.startswith(("https://github.com/", "git@github.com:")):
        raise Error("请核对个人配置仓库的 GitHub 来源。")
    return repository_slug(url)


def discover(workspace):
    """A prior machine snapshot identifies a local pairing. Never infer from the app repo."""
    choices = [p for p in workspace.iterdir() if not p.is_symlink() and (p / ".git").is_dir()
               and all((p / name).is_file() for name in (MACHINE, PROFILE, *restore.MODULES))]
    if len(choices) != 1:
        raise Error("没有唯一的本机配套仓库。请指定 GitHub 私人仓库 OWNER/NAME。")
    return origin(choices[0])


def private_head(slug):
    meta = restore.github(f"repos/{slug}")
    if (meta.get("private") is not True or meta.get("visibility") != "private"
            or meta.get("full_name", "").lower() != slug.lower()
            or meta.get("archived") is not False or meta.get("permissions", {}).get("push") is not True
            or meta["owner"]["login"].lower() != restore.github("user")["login"].lower()):
        raise Error("目标必须是当前 GitHub 账号本人的可写私人仓库，不能使用公开、归档或其他账号的仓库。")
    branch = meta["default_branch"]
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_./-]*", branch):
        raise Error("请核对目标默认分支。")
    commit, files = restore.download(slug)
    return branch, commit, files


def screened(files, home, codex):
    for key, data in files.items():
        if not key.startswith(("machine/", "profile/")):
            continue
        if (EXCLUDED.search(key) or PRIVATE.search(data) or PRIVATE.search(key.encode())
                or any(ord(char) < 32 for char in key) or "\\" in key
                or any(str(p).encode() + b"/" in data for p in (home, codex))
                or b"\0" in data or len(data) > 4 * 1024 * 1024):
            raise Error("快照含疑似凭据、会话、机器路径或不受支持的文件。请留在本机检查，不得推送。")
        data.decode("utf-8")
    if len(files) >= 1000 or sum(map(len, files.values())) > 32 * 1024 * 1024:
        raise Error("候选快照超过恢复工具的容量范围。")


def validate_machine(files):
    names = {k for k in files if k.startswith("machine/")}
    if not names:
        return
    meta = json.loads(files[MACHINE])
    hashes = meta["sha256"]
    if (meta["schema"] != 1 or not isinstance(hashes, dict)
            or names != {MACHINE} | {k for k in hashes if k.startswith("machine/")}
            or "machine/extensions.json" not in hashes
            or any(not k.startswith(("machine/", "profile/")) or digest(files[k]) != v
                   for k, v in hashes.items())):
        raise Error("本机清单与快照不符，请先核对已有私人仓库内容。")


def manifest(old, new):
    """Creation time and project trust counts are not user preferences."""
    new.pop("project_trust_count", None)
    if old:
        previous = json.loads(old)
        previous.pop("project_trust_count", None)
        if previous == dict(new, created_utc=previous["created_utc"]):
            return old
    return encode(new)


def portable_rules(original, current):
    """Keep the reviewed background instruction required by the portable plugin."""
    marker = "<!-- END CODEX AUTOMATIC MODEL ROUTING v1 -->"
    start = "<!-- BEGIN CODEX AUTOMATIC MODEL ROUTING v1 -->"

    def block(text):
        if text.count(start) != 1 or text.count(marker) != 1 or text.index(start) >= text.index(marker):
            raise Error("派工标记缺失或冲突，不能覆盖换机方案。")
        return text[text.index(start):text.index(marker)].splitlines(keepends=True)

    previous, source = block(original.decode()), block(current.decode())
    required = [line for line in previous if LIMIT in line and "delegate" in line]
    if len(required) != 1:
        raise Error("请先核对换机方案的后台派工限制。")
    line = required[0]
    if line in source:
        return current
    if any(LIMIT in x for x in source):
        raise Error("本机和换机方案的后台派工限制存在冲突。")
    index = previous.index(line)
    anchor = previous[index - 1]
    if source.count(anchor) != 1:
        raise Error("无法定位换机方案的后台派工限制，请先核对规则差异。")
    source.insert(source.index(anchor) + 1, line)
    text = current.decode()
    return (text[:text.index(start)] + "".join(source) + text[text.index(marker):]).encode()


def read_local(path):
    restore.check_path(path)
    if not path.is_file() or path.stat().st_size > 4 * 1024 * 1024:
        raise Error("缺少本机必要文件或文件过大。")
    return path.read_bytes()


def cli_version(folder):
    env = dict(HOME=str(folder), CODEX_HOME=str(folder / ".codex"), PATH=os.environ["PATH"])
    binary = shutil.which("codex") or "/usr/lib/chatgpt/resources/codex"
    result = run(binary, "--version", cwd=folder, env=env).decode().strip()
    if not re.fullmatch(r"codex-cli [0-9][\w.+-]*", result):
        raise Error("无法核实本机 Codex CLI 版本。")
    return result.split()[1]


def assemble(old, exported, home, codex, version):
    """Split exact machine files from the portable, pinned installer inputs."""
    config = tomllib.loads(read_local(codex / "config.toml").decode())
    info = json.loads(exported[PROFILE])
    for omitted in info["omitted_managed_or_unsupported"]:
        if omitted in ("user-skills/synced", "codex/skills/.system"):
            continue
        parts = Path(omitted).parts
        if parts[:1] == ("user-skills",):
            path = home / ".agents/skills" / Path(*parts[1:])
        elif parts[:2] == ("codex", "skills"):
            path = codex / Path(*parts[1:])
        else:
            raise Error("无法确认导出器跳过的资源。")
        restore.check_path(path)
        if not path.is_dir() or any(path.iterdir()):
            raise Error("有未覆盖的个人 Skill 文件，请核对软链、格式和隐私范围。")
    current = exported[RULES]
    try:
        machine = inventory(home, codex, config)
    except ValueError:
        raise Error("无法完整清点插件或 Skill。请核对插件版本、启动参数、目录和软链。") from None
    machine["machine/codex/AGENTS.md"] = current
    bindings = codex / "keybindings.json"
    if bindings.exists():
        machine["machine/codex/keybindings.json"] = read_local(bindings)
    exported[RULES] = portable_rules(old[RULES], current)
    separate = {RULES, PROFILE, "profile/antigravity.json"}
    for key in restore.HELPERS:
        data = read_local(home / ".local/bin" / Path(key).name)
        if key == restore.HELPERS[0] or data != old[key]:
            machine["machine/helpers/" + Path(key).name] = data
            separate.add(key)
        exported[key] = old[key]
    info["sha256"] = {k.removeprefix("profile/"): digest(v)
                      for k, v in sorted(exported.items()) if k != PROFILE}
    exported[PROFILE] = manifest(old[PROFILE], info)
    common = {k: v for k, v in exported.items() if k not in separate}
    machine[MACHINE] = manifest(old.get(MACHINE), {
        "schema": 1, "created_utc": info["created_utc"], "codex_cli": version,
        "shell_environment_inherit": config.get("shell_environment_policy", {}).get("inherit"),
        "sha256": {k: digest(v) for k, v in sorted((common | machine).items())},
    })
    generated = exported | machine
    # A missing directory on a partially configured computer must not erase a good backup.
    missing = [k for k in old if k.startswith(("profile/", "machine/")) and k not in generated]
    if missing:
        raise Error(f"本机会使私人仓库缺少 {len(missing)} 个已有文件，请先核实移除范围。")
    files = old | generated
    screened(generated, home, codex)
    validate_machine(files)
    for name in restore.validate(files):
        restore.destination(name, home, codex)
    return files


def snapshot(old, home, codex, folder):
    for source in (home, codex, codex / "agents", codex / "skills", home / ".agents/skills"):
        restore.check_path(source)
    if (codex / "AGENTS.override.md").exists():
        raise Error("请先核对优先于全局指令的 AGENTS.override.md。")
    validate_machine(old)
    # Do not import code or run tests directly out of a downloaded repository.
    names = restore.validate(old)
    for name in names:
        restore.destination(name, home, codex)
    for key in (*restore.MODULES, PROFILE, *("profile/" + k for k in names)):
        path = folder / key
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(old[key])
    restore.runner(folder, home, codex, "save")
    restore.runner(folder, home, codex, "verify")
    exported = {p.relative_to(folder).as_posix(): p.read_bytes()
                for p in (folder / "profile").rglob("*") if p.is_file()}
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        candidate = assemble(old, exported, home, codex, cli_version(Path(tmp)))
    for key, data in candidate.items():
        if key.startswith("profile/"):
            (folder / key).write_bytes(data)
    restore.runner(folder, home, codex, "verify")
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        target = Path(tmp)
        # Do not report a temporary, discarded test backup as a live backup.
        with redirect_stdout(None):
            restore.runner(folder, target, target / ".codex", "restore", True)
        if "Restore plan: 0 changed or new files." not in restore.runner(
                folder, target, target / ".codex", "restore"):
            raise Error("隔离恢复后仍有差异，不能提交。")
    return candidate


def git(folder, *args):
    return run("git", *args, cwd=folder)


def check_stage(folder, slug, branch, base, changes):
    """Recheck the staged content against a fresh export, including additions."""
    push_url = git(folder, "remote", "get-url", "--push", "--all", "origin").decode().strip()
    if (origin(folder).lower() != slug.lower()
            or not push_url.startswith(("https://github.com/", "git@github.com:"))
            or repository_slug(push_url).lower() != slug.lower()
            or git(folder, "branch", "--show-current").decode().strip() != branch
            or git(folder, "rev-parse", "HEAD").decode().strip() != base
            or git(folder, "diff", "--name-only")
            or git(folder, "ls-files", "--others", "--exclude-standard")):
        raise Error("临时仓库的来源、分支、基准或工作树发生变化，请重新准备。")
    paths = git(folder, "diff", "--cached", "--name-only", "-z").decode().split("\0")[:-1]
    if not changes or set(paths) != set(changes):
        raise Error("暂存范围与本次预览不一致。")
    git(folder, "diff", "--cached", "--check")
    for name, data in changes.items():
        expected_mode = b"100755" if name in EXECUTABLE else b"100644"
        if git(folder, "ls-files", "--stage", "--", name).split()[0] != expected_mode:
            raise Error("暂存文件权限与快照约定不符。")
        staged = git(folder, "show", ":" + name)
        if name in (PROFILE, MACHINE):
            tick = json.loads(staged)["created_utc"]
            if not re.fullmatch(r"[0-9T:.+-]{20,35}", tick):
                raise Error("快照时间格式无效。")
            data = encode(dict(json.loads(data), created_utc=tick))
        if staged != data:
            raise Error("待提交内容与本机不一致，请重新准备。")


def prepare(slug, branch, base, changes):
    root = Path(tempfile.mkdtemp(prefix="codex-private-"))
    folder = root / "repo"
    try:
        run("gh", "repo", "clone", "github.com/" + slug, str(folder), "--", "--single-branch",
            "--no-tags", "--quiet", "--branch", branch)
        if (git(folder, "rev-parse", "HEAD").decode().strip() != base
                or git(folder, "status", "--porcelain")):
            raise Error("远端版本已变动或临时检出有改动，请重新核对。")
        for name, data in changes.items():
            path = folder / name
            restore.check_path(path)
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            path.write_bytes(data)
            path.chmod(0o700 if name in EXECUTABLE else 0o600)
        git(folder, "add", "--", *changes)
        check_stage(folder, slug, branch, base, changes)
        return folder
    except BaseException:
        shutil.rmtree(root)
        raise


def save(repo=None, stage=False, check=None, verify=None):
    slug = repository_slug(repo) if repo else discover(restore.ROOT.parent)
    branch, base, old = private_head(slug)
    if verify is not None and verify != base:
        raise Error("GitHub 默认分支与待核对的提交不同。")
    home = Path.home()
    codex = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    with tempfile.TemporaryDirectory(prefix="codex-export-") as tmp:
        files = snapshot(old, home, codex, Path(tmp))
    changes = {k: v for k, v in files.items() if old.get(k) != v}
    info = json.loads(files[MACHINE])
    ext = json.loads(files["machine/extensions.json"])
    omitted = json.loads(files[PROFILE])["omitted_managed_or_unsupported"]
    print(f"已核对本人私人仓库，默认分支 {branch}，基准 {base}。")
    print(f"本机清单 {len(info['sha256'])} 项，插件 {len(ext['plugins'])} 项，"
          f"个人 Skill {len(ext['skills']['user'])} 项。导出器跳过 {len(omitted)} 项，按清单核对范围。")
    print(f"隔离恢复复查零差异。待变更 {len(changes)} 个文件。")
    if check is not None:
        check_stage(check, slug, branch, base, changes)
        print("已重新核对暂存内容、私人仓库和基准提交，尚未提交或推送。")
    elif verify is not None:
        if changes:
            raise Error("远端提交存在，但与当前本机快照不同，请核对后续配置变化。")
        print("已从 GitHub 读回指定提交，两份清单与本机复核一致。")
    elif changes and stage:
        folder = prepare(slug, branch, base, changes)
        print(f"仅在隔离副本暂存，尚未提交或推送。目录 {folder}")
    elif changes:
        print("仅预览，未提交或推送。")
    else:
        print("远端已一致，无需提交。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", help="GitHub OWNER/NAME or repository URL")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--prepare", action="store_true", help="stage a changed snapshot in a temporary clone")
    mode.add_argument("--check", type=Path, help="recheck the temporary clone before committing")
    mode.add_argument("--verify", help="read back a published commit from the private default branch")
    args = parser.parse_args()
    try:
        save(args.repo, args.prepare, args.check, args.verify)
    except Error as exc:
        print(f"同步停止。{exc}", file=sys.stderr)
        return 1
    except (OSError, ValueError, KeyError, TypeError, IndexError, AttributeError, subprocess.TimeoutExpired):
        print("同步停止。请在本机核对仓库、快照格式、插件路径、权限和依赖。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    sys.exit(main())
