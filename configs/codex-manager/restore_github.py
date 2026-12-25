"""Preview or restore a reviewed Codex profile from a user-selected private GitHub repo."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from github_snapshot import repository_slug, snapshot_files  # noqa: E402

# Compatibility pins for the reviewed v1 installer, its two executable helpers
# and the Antigravity 2.14.2 recipe. No account, remote or preference is pinned.
MODULES = ("sync.py", "antigravity.py", "agy_source.py")
HELPERS = ("profile/helpers/codex-antigravity", "profile/helpers/codex-routing-metrics")
PINS = {
    MODULES: "617bee8beeb48a5705c0991bd02d13a156629e20d5ad6f4093ad142fb2c505fe",
    HELPERS: "8633a0a0397884edd13da3c674c653804b117da1ff12e0fa77610d1721b9a1d4",
    ("profile/antigravity.json",): "a82253a565217a3f5566e3e53f7aafbffb5cc60398c246fb4dee9639ca22e8a2",
}
REQUIRED = {"config.toml", "codex/AGENTS.md", "service-setup.json", "antigravity.json",
            *(f"codex/agents/routing_{role}.toml" for role in ("astra_advisor", "sol", "luna"))}
MAX_DOWNLOAD = 16 * 1024 * 1024


class RestoreError(Exception):
    """Only bounded messages, never raw API, config or subprocess diagnostics."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise RestoreError("参数无效。请提供 --repo OWNER/NAME，应用时加 --apply --plan 预览编号。")


def github(endpoint, *, archive=False):
    env = dict(os.environ, GH_PROMPT_DISABLED="1", GH_NO_UPDATE_NOTIFIER="1")
    env.pop("GH_DEBUG", None)
    limit = MAX_DOWNLOAD if archive else 1024 * 1024
    with tempfile.TemporaryFile() as output:
        try:
            result = subprocess.run(
                ["gh", "api", "--hostname", "github.com", endpoint],
                stdin=subprocess.DEVNULL, stdout=output, stderr=subprocess.DEVNULL,
                env=env, timeout=90,
            )
        except FileNotFoundError:
            raise RestoreError("缺少 GitHub CLI（gh）。请先准备 gh 并在本机登录。") from None
        if result.returncode:
            raise RestoreError("GitHub 请求失败。请核对仓库名、网络和本机 gh 的登录及读取权限。")
        output.seek(0)
        data = output.read(limit + 1)
        if len(data) > limit:
            raise RestoreError("GitHub 返回内容超出配置快照大小限制。")
        return data if archive else json.loads(data)


def download(slug):
    path = f"repos/{slug}"
    info = github(path)
    if (info.get("private") is not True or info.get("visibility") != "private"
            or info.get("full_name", "").lower() != slug.lower()):
        raise RestoreError("只接受名称匹配的 GitHub 私人仓库，请检查来源。")
    # With no sha, GitHub starts at the repository's default branch.
    commits = github(f"{path}/commits?per_page=1")
    if not commits or not re.fullmatch(r"[a-f0-9]{40}", commits[0].get("sha", "")):
        raise RestoreError("没有可用的默认分支提交。")
    commit = commits[0]["sha"]
    data = github(f"{path}/zipball/{commit}", archive=True)
    return commit, snapshot_files(data, commit)


def validate(files):
    # The remote manifest covers data integrity, not permission to run code.
    for names, expected in PINS.items():
        if any(k not in files for k in names):
            raise RestoreError("仓库缺少配套的完整恢复脚本、工具或插件方案。")
        digest = hashlib.sha256(b"".join(hashlib.sha256(files[k]).digest() for k in names))
        if digest.hexdigest() != expected:
            raise RestoreError("恢复脚本、可执行工具或插件方案版本未经核对，未运行。")
    manifest = json.loads(files["profile/manifest.json"])
    hashes = manifest["sha256"]
    names = {k.removeprefix("profile/") for k in files if k.startswith("profile/")}
    if (manifest.get("schema") != 1 or not REQUIRED.issubset(hashes)
            or names != set(hashes) | {"manifest.json"} or "manifest.json" in hashes):
        raise RestoreError("个人快照清单不完整或格式不受支持。")
    for name, expected in hashes.items():
        data = files[f"profile/{name}"]
        if hashlib.sha256(data).hexdigest() != expected:
            raise RestoreError("个人快照文件校验失败。")
    return sorted(hashes)


def destination(name, home, codex):
    parts = Path(name).parts
    if name in ("service-setup.json", "antigravity.json"):
        return None
    if name == "config.toml" or name == "codex/AGENTS.md":
        return codex / parts[-1]
    if "profile/" + name in HELPERS:
        return home / ".local/bin" / parts[-1]
    if len(parts) == 3 and parts[:2] == ("codex", "agents") and name.endswith(".toml"):
        return codex / "agents" / parts[-1]
    if (len(parts) >= 3 and parts[0] == "user-skills") or (
            len(parts) >= 4 and parts[:2] == ("codex", "skills")):
        relative = parts[1:] if parts[0] == "user-skills" else parts[2:]
        if relative[0] != "synced" and not any(p.startswith(".") for p in relative):
            base = home / ".agents/skills" if parts[0] == "user-skills" else codex / "skills"
            return base.joinpath(*relative)
    raise RestoreError("清单含不在允许范围内的目标。")


def check_path(path):
    if not path.is_absolute() or ".." in path.parts or path.is_relative_to(ROOT):
        raise RestoreError("目标必须使用项目外的绝对路径。")
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise RestoreError("目标路径含软链，未写入。")


def plan_id(slug, commit, names, home, codex):
    """Bind approval to this source, user, destination and existing personal files."""
    items = [slug.lower(), commit, str(home), str(codex), os.getuid()]
    for name in names:
        path = destination(name, home, codex)
        if path is None:
            continue
        check_path(path)
        if not path.exists():
            items.append([name, None])
            continue
        info = path.stat()
        if (not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid()
                or info.st_size > 8 * 1024 * 1024):
            raise RestoreError("已有目标不是当前用户拥有的普通配置文件或文件过大。")
        items.append([name, info.st_mode, info.st_gid, hashlib.sha256(path.read_bytes()).hexdigest()])
    return hashlib.sha256(json.dumps(items).encode()).hexdigest()


def runner(folder, home, codex, action, apply=False):
    # Isolated stdlib and the three pinned modules only. Strip GitHub,
    # provider and shell credentials inherited by the parent process.
    env = {k: os.environ[k] for k in ("PATH", "LANG", "LC_ALL", "SSL_CERT_FILE", "SSL_CERT_DIR")
           if k in os.environ}
    env.update(HOME=str(home), CODEX_HOME=str(codex))
    # This directory contains only the reviewed modules and profile data.
    # Their antigravity.py must take precedence over Python's homonym.
    command = [sys.executable, "-ISB", "-c",
               "import sys;sys.path.insert(0,sys.argv.pop(1));import sync;sync.main()",
               str(folder), action]
    if apply:
        command.append("--apply")
    proc = subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=400)
    text = proc.stdout.decode(errors="replace")
    for line in text.splitlines():
        if ".local/state/codex-config-sync/" in line and "Local backup: " in line:
            backup = Path(line.split("Local backup: ", 1)[1])
            if backup.parent == home / ".local/state/codex-config-sync" and backup.is_dir():
                print(f"本机备份 {backup}", flush=True)
    if proc.returncode:
        error = proc.stderr.decode(errors="replace")
        for signal, help_text in (
            ("AGENTS.override.md", "请先核对目标机 AGENTS.override.md 的优先级。"),
            ("Install ", "请检查 Codex、Node.js 20+ 和 Antigravity CLI（agy）是否齐备。"),
            ("Conflicting or disabled", "插件已禁用或注册冲突，请先核对本机选择。"),
            ("registration requires", "已存在其他 Antigravity 注册，请先核对。"),
            ("Plugin file differs", "现有插件与目标版本或路径不符。"),
        ):
            if signal in error:
                raise RestoreError(help_text)
        raise RestoreError(f"{action} 未通过（退出码 {proc.returncode}），请核对快照、依赖和本机冲突。")
    return text


def preflight(folder, home, codex):
    runner(folder, home, codex, "verify")
    ordinary = runner(folder, home, codex, "restore")
    plugin = runner(folder, home, codex, "antigravity")
    match = re.search(r"Restore plan: (\d+) changed or new files", ordinary)
    if not match:
        raise RestoreError("无法确认普通恢复计划。")
    return int(match[1]), "Already matches. No changes." in plugin


def check_programs(home, folder):
    """Reject incompatible local clients before installing any preferences."""
    paths = [home / ".local/bin", *(Path(p) for p in os.get_exec_path() if os.path.isabs(p))]
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        env = {"HOME": tmp, "CODEX_HOME": tmp, "PATH": os.environ.get("PATH", os.defpath)}

        def probe(name, *args):
            candidates = [Path(name)] if os.path.isabs(name) else [d / name for d in paths]
            if name == "codex":
                candidates.append(Path("/usr/lib/chatgpt/resources/codex"))
            binary = next((p for p in candidates if p.is_file() and os.access(p, os.X_OK)), None)
            if binary is None:
                raise RestoreError(f"请先准备 {name}。")
            proc = subprocess.run([binary, *args], cwd=tmp, env=env, stdin=subprocess.DEVNULL,
                                  capture_output=True, timeout=30)
            if proc.returncode:
                raise RestoreError(f"{name} 无法完成兼容性检查。")
            return proc.stdout + proc.stderr

        probe("/usr/bin/python3", "-IB", "-c", "import tomllib")
        version = re.match(rb"v([0-9]+)\.", probe("node", "--version"))
        if not version or int(version[1]) < 20:
            raise RestoreError("需要 Node.js 20 或更高版本。")
        options = probe("agy", "--help")
        if not all(flag in options for flag in (b"--sandbox", b"--model", b"--print")):
            raise RestoreError("当前 agy 缺少派工所需参数。")
        probe("codex", "plugin", "marketplace", "add", "--help")
        probe("codex", "plugin", "add", "--help")


def restore(repo, apply=False, plan=None):
    try:
        slug = repository_slug(repo)
    except ValueError:
        raise RestoreError("请指定一个 GitHub 仓库，例如 OWNER/NAME 或不含凭据的 HTTPS 地址。") from None
    if apply != bool(plan) or (plan and not re.fullmatch(r"[0-9a-f]{64}", plan)):
        raise RestoreError("先预览，然后同时传入 --apply 和 --plan 预览编号。")
    home = Path.home()
    codex = Path(os.environ.get("CODEX_HOME") or home / ".codex")
    for path in (home, codex, home / ".local/state/codex-config-sync"):
        check_path(path)
    commit, files = download(slug)
    names = validate(files)
    token = plan_id(slug, commit, names, home, codex)
    if apply and plan != token:
        raise RestoreError("仓库版本或目标文件已变化，请重新预览。")
    print(f"已核对私人仓库 {slug}，提交 {commit}，快照 {len(names)} 个文件。", flush=True)
    with tempfile.TemporaryDirectory(prefix="codex-profile-") as tmp:
        folder = Path(tmp)
        for key in (*MODULES, "profile/manifest.json", *(f"profile/{n}" for n in names)):
            target = folder / key
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            target.write_bytes(files[key])
        count, ready = preflight(folder, home, codex)
        print(f"普通恢复变更 {count} 项。Antigravity MCP 及派工资源{'已匹配' if ready else '需要同步'}。")
        replaced = [name for name in names if (path := destination(name, home, codex))
                    and path.name != "config.toml" and path.exists()
                    and path.read_bytes() != files["profile/" + name]]
        if replaced:
            print(f"备份后将替换 {len(replaced)} 个同名资源，"
                  f"{'包括' if 'codex/AGENTS.md' in replaced else '不包括'}全局 AGENTS.md。")
        if not apply:
            print(f"预览编号 {token}")
            return
        check_programs(home, folder)
        if plan_id(slug, commit, names, home, codex) != token:
            raise RestoreError("预检期间目标文件已变化，请重新预览。")
        runner(folder, home, codex, "restore", True)
        print("个人偏好、全局指令、同名 Agent、Skill 和派工工具已处理。", flush=True)
        try:
            runner(folder, home, codex, "antigravity", True)
        except (RestoreError, OSError, subprocess.TimeoutExpired):
            print("普通恢复已完成，插件阶段未确认完成。保留上方备份并重新预览。", file=sys.stderr)
            raise
        if preflight(folder, home, codex) != (0, True):
            raise RestoreError("写入后仍有差异，请检查本机备份和配置。")
        print("快照复核一致。尚需验证新会话、插件连接、模型档位和真实派工。")


def main():
    ap = Parser(description=__doc__)
    ap.add_argument("--repo", required=True, help="GitHub OWNER/NAME or repository URL")
    ap.add_argument("--apply", action="store_true", help="restore after successful preview")
    ap.add_argument("--plan", help="preview ID for this commit and target")
    try:
        args = ap.parse_args()
        restore(args.repo, args.apply, args.plan)
    except RestoreError as exc:
        print(f"恢复停止。{exc}", file=sys.stderr)
        return 1
    except (ValueError, KeyError, IndexError, TypeError, AttributeError, OSError, subprocess.TimeoutExpired):
        print("恢复停止。请检查快照格式、文件权限、网络和依赖，核对上方已完成的阶段。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    sys.exit(main())
