#!/usr/bin/env python3
"""Reset the current user's default Pi CLI profile on Linux, never the installation."""

import argparse
import json
import os
from pathlib import Path
import pwd
import re
import shutil
import stat
import sys
import tempfile


PLUGIN_BACKUP = re.compile(r'pi-plugins-backup-[0-9]{8}-[0-9]{6}-[a-zA-Z0-9]{6}')
STAGING = '.pi-reset-pending-'


def metadata(path):
    try:
        return path.lstat()
    except FileNotFoundError:
        return None


def directory(path):
    info = metadata(path)
    if not info:
        return False
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid():
        raise RuntimeError(f"拒绝软链、非目录或非本人目录：{path}")
    return True


def check_profile(home):
    if os.getuid() == 0 or os.getuid() != os.geteuid():
        raise RuntimeError("请用普通用户执行，不要使用 sudo")
    if home != Path(pwd.getpwuid(os.getuid()).pw_dir) or home.resolve(strict=True) != home:
        raise RuntimeError("HOME 与当前账户的真实主目录不一致")
    if not directory(home):
        raise RuntimeError("找不到主目录")
    agent = home / '.pi/agent'
    for key, default in [('PI_CODING_AGENT_DIR', agent),
                         ('PI_CODING_AGENT_SESSION_DIR', agent / 'sessions')]:
        if os.getenv(key) and Path(os.environ[key]).expanduser() != default:
            raise RuntimeError(f"检测到自定义 {key}，不处理非默认配置")
    if directory(agent.parent) and directory(agent):
        # Pi's managed installer can put the program itself under the profile.
        install = agent / 'install'
        info = metadata(install)
        if info and stat.S_ISDIR(info.st_mode) and any(
            metadata(install / name) for name in ('managed-install.json', 'current-version')
        ):
            raise RuntimeError(f"清理目录内检测到 Pi 托管安装，已停止以保留程序：{install}")
        settings = agent / 'settings.json'
        info = metadata(settings)
        if info:
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
                raise RuntimeError("无法安全检查 settings.json")
            # Pi accepts settings with or without a UTF-8 byte order mark.
            data = json.loads(settings.read_text(encoding='utf-8-sig'))
            if not isinstance(data, dict) or data.get('sessionDir'):
                raise RuntimeError("settings.json 结构异常或指定了 sessionDir，请先核对会话位置")


def mount_points():
    for line in Path('/proc/self/mountinfo').read_bytes().splitlines():
        raw = re.sub(rb'\\([0-7]{3})', lambda m: bytes([int(m[1], 8)]), line.split()[4])
        yield Path(os.fsdecode(raw))


def reject_mounts(paths):
    for mount in mount_points():
        if any(mount.is_relative_to(path) for path in paths):
            raise RuntimeError(f'目标包含挂载点：{mount}')


def inventory(home):
    check_profile(home)
    candidates = [home / '.pi/agent', home / '.pi-lens']
    parents = [home, home / '.pi']
    state = home / '.local/state'
    if directory(state.parent) and directory(state):
        parents.append(state)
        for entry in sorted(state.iterdir()):
            if not PLUGIN_BACKUP.fullmatch(entry.name) or not directory(entry):
                continue
            for name in ('settings.json', 'preserved.sha256'):
                info = metadata(entry / name)
                if not info or not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid():
                    raise RuntimeError(f"无法确认插件备份：{entry}")
            candidates.append(entry)
    for parent in parents:
        if directory(parent):
            for child in parent.iterdir():
                if child.name.startswith(STAGING):
                    raise RuntimeError(f"发现未清理的暂存目录，请先人工核对：{child}")
    targets = {}
    for path in candidates:
        if directory(path):
            info = path.lstat()
            targets[path] = (info.st_dev, info.st_ino)
    reject_mounts(targets)
    return targets


def pi_processes():
    for proc in Path('/proc').iterdir():
        if not proc.name.isdecimal():
            continue
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            name = (proc / 'comm').read_bytes().strip().lower()
            if name in (b'pi', b'pi-desktop', b'pi desktop', b'pi-lens'):
                yield int(proc.name)
            elif name.startswith((b'node', b'electron', b'bun')):
                args = (proc / 'cmdline').read_bytes().split(b'\0')[:2]
                if any(Path(os.fsdecode(arg)).name in ('pi', 'pi-desktop') or
                       b'/pi-coding-agent/' in arg or b'/pi-desktop/' in arg for arg in args):
                    yield int(proc.name)
        except (FileNotFoundError, ProcessLookupError):
            continue  # exited during enumeration


def busy_reason():
    pids = sorted(pi_processes())
    if pids or os.getenv('PI_CODING_AGENT') or os.getenv('PI_SESSION_FILE') or os.getenv('AI_AGENT') == 'pi':
        return f'请先退出所有 Pi 和 Desktop，再从普通终端执行。检测到的 PID：{pids}'
    return None


def require_idle():
    if reason := busy_reason():
        raise RuntimeError(reason)


def reset(home, targets):
    require_idle()
    if not shutil.rmtree.avoids_symlink_attacks or inventory(home) != targets:
        raise RuntimeError("目标发生变化或不支持安全递归删除")
    # Rename within each parent to retain ownership/mode and avoid cross-device copies.
    staged = {}
    try:
        for path, identity in targets.items():
            folder = Path(tempfile.mkdtemp(prefix=STAGING, dir=path.parent))
            saved = folder / path.name
            staged[path] = saved
            print(f"临时保存：{path} → {saved}", flush=True)
            path.rename(saved)
            info = saved.lstat()
            if not stat.S_ISDIR(info.st_mode) or (info.st_dev, info.st_ino) != identity:
                raise RuntimeError(f"暂存时目标发生变化：{path}")
        reject_mounts([saved.parent for saved in staged.values()])
        require_idle()
        if any(metadata(path) for path in targets):
            raise RuntimeError("有目标被重新创建")
    except BaseException:
        for path, saved in reversed(staged.items()):
            try:
                if metadata(saved) and not metadata(path):
                    saved.rename(path)
                saved.parent.rmdir()
            except OSError:
                print(f"未能自动恢复，请人工核对：{saved}", file=sys.stderr)
        raise
    # Point of no return. Never report success if interrupted or a profile reappears.
    try:
        for saved in staged.values():
            shutil.rmtree(saved.parent)
        require_idle()
        if inventory(home):
            raise RuntimeError('清理后又发现 Pi 数据，请重新预览')
    except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as exc:
        raise RuntimeError(f'已进入永久删除阶段，可能只删除了一部分，请核对以上路径。{exc}') from exc


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--apply', action='store_true', help='永久删除列出的数据，不保留恢复副本')
    args = parser.parse_args()
    try:
        home = Path.home()
        targets = inventory(home)
        print('Pi CLI 默认配置：含凭证、模型、规则、扩展、全部本地会话和旧备份；另含 Pi Lens。')
        if home / '.pi/agent' in targets:
            print('Pi Desktop 也会失去此目录中的共享数据。桌面版独立设置不在清理范围内。')
        for path in targets:
            print(f'  {path}')
        if not targets:
            print('指定范围内没有待清理目录。')
        elif not args.apply:
            print('仅预览，未删除。执行 --apply 将永久删除以上目录，不可撤销。')
            if reason := busy_reason():
                print(f'执行条件未满足：{reason}')
        else:
            reset(home, targets)
            print('Pi CLI 重置完成，已核对目标和临时保存目录均不存在。')
        return 0
    except (OSError, ValueError, RuntimeError, KeyboardInterrupt) as exc:
        print(f'未完成：{exc or "已中断"}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
