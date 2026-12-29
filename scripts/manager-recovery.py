#!/usr/bin/env python3
"""One GitHub device authorization for all checked-out managers."""
from __future__ import annotations

from contextlib import contextmanager
import importlib
import json
from pathlib import Path
import sys

MODULES = Path(__file__).resolve().parents[1] / "modules"
NAMES = ("codex-manager", "pi-manager", "antigravity-manager")
COMMON = ("github_recovery.py", "recovery_setup.py", "recovery_writer.py", "recovery_core.py", "recovery_github.py")
sys.path.insert(0, str(MODULES / NAMES[0]))
import github_recovery as cli


def preflight():
    for name in NAMES:
        root = MODULES / name
        if (not (root / "recovery_adapter.py").is_file() or
                any((root / src).read_bytes() != (MODULES / NAMES[0] / src).read_bytes()
                    for src in COMMON)):
            raise cli.RecoveryError("请先检出三个子模块并核对恢复程序版本。")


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
        failures = 0
        for name in NAMES:
            try:
                with adapter_for(name) as adapter:
                    result = cli.run(args, store, adapter)
                    print(json.dumps(result, ensure_ascii=False), flush=True)
                    if result.get("backup_enrolled") is False:
                        failures += 1
            except (cli.RecoveryError, cli.GitHubError) as exc:
                print(f"{name} 未完成。{exc}", file=sys.stderr)
                failures += 1
            except Exception:
                print(f"{name} 未完成。请复查本地设置、备份和安全存储。", file=sys.stderr)
                failures += 1
        return int(bool(failures))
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
