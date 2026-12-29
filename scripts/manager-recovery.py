#!/usr/bin/env python3
"""One GitHub device authorization for all checked-out managers."""
from __future__ import annotations

from contextlib import contextmanager
import importlib
from pathlib import Path
import sys

MODULES = Path(__file__).resolve().parents[1] / "modules"
NAMES = ("codex-manager", "pi-manager", "antigravity-manager")
COMMON = ("github_recovery.py", "recovery_setup.py", "recovery_writer.py", "recovery_core.py",
          "recovery_github.py", "recovery_transaction.py", "recovery_apps.json")


def preflight():
    missing = []
    for name in NAMES:
        root = MODULES / name
        if root.is_symlink() or any(not (root / src).is_file() or (root / src).is_symlink()
                                    for src in (*COMMON, "recovery_adapter.py")):
            missing.append("modules/" + name)
    if missing:
        raise SystemExit("缺少完整模块。先核对 .gitmodules 中的来源和私库访问权限，再在父仓根运行 "
                         "git submodule update --init -- " + " ".join(missing))
    for src in COMMON:
        if len({(MODULES / name / src).read_bytes() for name in NAMES}) != 1:
            raise SystemExit("模块公共恢复文件不一致，请先核对本地改动和父仓锁定版本。" + src)


try:
    preflight()
except OSError:
    raise SystemExit("无法读取模块，请检查检出状态和文件权限。") from None
sys.path.insert(0, str(MODULES / NAMES[0]))
import github_recovery as cli


@contextmanager
def adapter_for(name):
    # Standalone modules use unqualified imports (notably native_files and secret_vault).
    # Do not reuse those imports when switching to a different manager.
    paths = sys.path[:]
    before = set(sys.modules)
    sys.path.insert(0, str(MODULES / name))
    try:
        adapter = importlib.import_module("recovery_adapter")
        if adapter.MANAGER != name or Path(adapter.__file__).resolve().parent != MODULES / name:
            raise cli.RecoveryError("模块入口不匹配。")
        yield adapter
    finally:
        sys.path[:] = paths
        for key in set(sys.modules) - before:
            source = getattr(sys.modules.get(key), "__file__", None)
            if source and Path(source).resolve().is_relative_to(MODULES):
                del sys.modules[key]


def main():
    args = cli.arguments()
    if args.plan:
        raise SystemExit("如需指定单个预览编号，请从对应模块入口恢复。")
    store = None
    try:
        preflight()
        store = cli.login(args)
        return cli.batch(args, store, NAMES, adapter_for)
    except (cli.GitHubError, cli.RecoveryError) as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except Exception:
        print("未完成。请检查模块、网络和登录状态。", file=sys.stderr)
        return 1
    finally:
        if store is not None:
            store.close()


if __name__ == "__main__":
    raise SystemExit(main())
