#!/usr/bin/env python3
"""Keep the Ubuntu command and import names, with one implementation in codex-manager."""
import importlib.util
from pathlib import Path
import runpy
import sys
import unittest

entry = Path(__file__).absolute()
module = entry.parents[2] / "modules/codex-manager"
target = module / "configs/codex-routing" / entry.name
hint = "请在父仓根运行 git submodule update --init -- modules/codex-manager"
testing = entry.name.startswith("test_")
if not (module / "AGENTS.md").is_file() or not target.is_file():
    if testing:
        raise unittest.SkipTest(hint)
    raise SystemExit(hint)

if __name__ == "__main__":
    sys.path.insert(0, str(target.parent))
    if testing:
        unittest.main(module=entry.stem)
    else:
        runpy.run_path(str(target), run_name="__main__")
elif testing:
    def load_tests(loader, tests, pattern):
        # Keep discovery rooted in the caller, even when source imports add search paths.
        original = sys.path[:]
        try:
            sys.path.insert(0, str(target.parent))
            spec = importlib.util.spec_from_file_location("_module_" + entry.stem, target)
            suite = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(suite)
            return loader.loadTestsFromModule(suite)
        finally:
            sys.path[:] = original
else:
    spec = importlib.util.spec_from_file_location(__name__, target)
    implementation = importlib.util.module_from_spec(spec)
    sys.modules[__name__] = implementation
    spec.loader.exec_module(implementation)
