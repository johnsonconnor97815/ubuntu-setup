"""Read-only, local extension inventory. Managed resource bodies are not exported."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat

__all__ = ["inventory"]

PLUGIN = "antigravity-mcp@pymodel-antigravity-mcp"
MARKET, NAME = "pymodel-antigravity-mcp", "antigravity-mcp"
MAX_FILE = 8 * 1024 * 1024
ERROR = "Invalid or unsupported local extension data."
REVIEWED_WRAPPER_SHA256 = "bfa24fce08c57324daeadfa74105017af56222f7d0236de7b8b48bbe1412da7b"


def _check(path: Path) -> Path:
    if not path.is_absolute() or ".." in path.parts:
        raise ValueError(ERROR)
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError(ERROR)
    return path


def _read(path: Path) -> bytes:
    _check(path)
    info = path.stat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_FILE:
        raise ValueError(ERROR)
    return path.read_bytes()


def _object(path: Path) -> dict:
    value = json.loads(_read(path))
    if not isinstance(value, dict):
        raise ValueError(ERROR)
    return value


def _manifest(root: Path) -> Path:
    for name in (".codex-plugin/plugin.json", ".claude-plugin/plugin.json"):
        path = _check(root / name)
        if path.exists():
            return path
    raise ValueError(ERROR)


def _json(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2) + "\n").encode()


def _name(value: str) -> str:
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_.@+-]+", value):
        raise ValueError(ERROR)
    return value


def _files(root: Path):
    """Walk only fixed inventory roots; never follow links from package metadata."""
    _check(root)
    count = 0
    for folder, directories, files in os.walk(root, followlinks=False):
        for name in directories + files:
            path = _check(Path(folder) / name)
            count += 1
            if count > 8192:
                raise ValueError(ERROR)
            if name in files:
                yield path


def _skills(root: Path) -> list[str]:
    _check(root)
    if not root.exists():
        return []
    # Personal skill entries may themselves be links; record their names only.
    return sorted(_name(p.name) for p in root.iterdir()
                  if not p.name.startswith(".") and p.name != "synced"
                  and (p / "SKILL.md").is_file())


def _template(home: Path, codex: Path, root: Path, version: str) -> dict[str, bytes]:
    manifest = _object(_manifest(root))
    if manifest.get("mcpServers") != "./.codex-plugin/mcp.json":
        raise ValueError(ERROR)
    launch = _object(root / ".codex-plugin/mcp.json")
    if set(launch) != {"mcpServers"} or set(launch["mcpServers"]) != {"antigravity"}:
        raise ValueError(ERROR)
    server = launch["mcpServers"]["antigravity"]
    if (not isinstance(server, dict)
            or set(server) - {"command", "args", "startup_timeout_sec", "tool_timeout_sec", "env"}
            or type(server["tool_timeout_sec"]) is not int
            or not 0 < server["tool_timeout_sec"] <= 86400):
        raise ValueError(ERROR)
    if "startup_timeout_sec" in server and (type(server["startup_timeout_sec"]) is not int
                                            or not 0 < server["startup_timeout_sec"] <= 3600):
        raise ValueError(ERROR)
    if server["command"] not in ("node", "/usr/bin/node", "/bin/node", str(home / ".local/bin/node")):
        raise ValueError(ERROR)
    candidates = [root, home / ".local/share/codex/marketplaces" / MARKET,
                  home / ".local/share/codex/marketplaces" / MARKET / version]
    launch_root = next((p for p in candidates
                        if server["args"] == [str(p / "plugin-runtime/index.js")]), None)
    if launch_root is None:
        raise ValueError(ERROR)
    _check(launch_root)
    env = server["env"]
    options = {"AGY_SKIP_PERMISSIONS": {"true", "false"}, "AGY_SANDBOX": {"true", "false"},
               "AGY_UPDATE_CHECK": {"notify", "off"}, "AGY_ON_FAILURE": {"strict", "fallback"}}
    if (not isinstance(env, dict) or set(env) - {*options, "AGY_PATH", "AGY_MODEL_DELEGATE"}
            or not {"AGY_PATH", "AGY_SANDBOX", "AGY_SKIP_PERMISSIONS"}.issubset(env)):
        raise ValueError(ERROR)
    for key, value in env.items():
        if not isinstance(value, str):
            raise ValueError(ERROR)
        if key in options and value not in options[key]:
            raise ValueError(ERROR)
        if key == "AGY_MODEL_DELEGATE" and not re.fullmatch(r"gemini-[A-Za-z0-9.-]+", value):
            raise ValueError(ERROR)
    result = {}
    env = dict(env)
    if env["AGY_PATH"] == str(launch_root / "agy-local"):
        data = _read(root / "agy-local")
        if hashlib.sha256(data).hexdigest() != REVIEWED_WRAPPER_SHA256:
            raise ValueError(ERROR)
        result["machine/antigravity/agy-local"] = data
        env["AGY_PATH"] = "${PLUGIN_ROOT}/agy-local"
    elif env["AGY_PATH"] in (str(home / ".local/bin/agy"), "/usr/bin/agy", "/usr/local/bin/agy"):
        env["AGY_PATH"] = "${AGY}"
    else:
        raise ValueError(ERROR)
    server = dict(server, command="${NODE}", args=["${PLUGIN_ROOT}/plugin-runtime/index.js"], env=env)
    result["machine/antigravity/mcp.template.json"] = _json({"mcpServers": {"antigravity": server}})
    hashes = {}
    for path in sorted(_files(root)):
        relative = path.relative_to(root).as_posix()
        # A local marketplace may supply the actual executable outside the cache.
        if launch_root != root and relative in ("plugin-runtime/index.js", "agy-local"):
            if _read(launch_root / relative) != _read(path):
                raise ValueError(ERROR)
        if relative not in {"agy-local", ".codex-plugin/mcp.json"}:
            hashes[relative] = hashlib.sha256(_read(path)).hexdigest()
    result["machine/antigravity/package-checksums.json"] = _json(
        {"plugin": PLUGIN, "version": version, "sha256": hashes})
    return result


def inventory(home: Path, codex: Path, config: dict) -> dict[str, bytes]:
    """Return portable machine/ records, without writing or invoking a program."""
    try:
        home, codex = _check(home), _check(codex)
        configured = config.get("plugins", {})
        if not isinstance(configured, dict):
            raise ValueError(ERROR)
        for key, value in configured.items():
            _name(key)
            if (not isinstance(value, dict) or set(value) != {"enabled"}
                    or type(value["enabled"]) is not bool):
                raise ValueError(ERROR)
        plugins, roots = {}, {}
        cache = _check(codex / "plugins/cache")
        if cache.exists():
            for market in sorted(cache.iterdir()):
                _check(market)
                if not market.is_dir():
                    continue
                for plugin in sorted(market.iterdir()):
                    _check(plugin)
                    if not plugin.is_dir():
                        continue
                    versions = []
                    for root in plugin.iterdir():
                        if root.name == "latest" and root.is_symlink():
                            continue
                        _check(root)
                        if root.is_dir() and any((root / p).exists() for p in (
                                ".codex-plugin/plugin.json", ".claude-plugin/plugin.json")):
                            versions.append(root)
                    if not versions:
                        continue
                    # Version cache ordering cannot establish which package is active.
                    if len(versions) > 1:
                        alias = plugin / "latest"
                        if not alias.is_symlink() or alias.resolve() not in versions:
                            raise ValueError(ERROR)
                        root = alias.resolve()
                    else:
                        root = versions[0]
                    meta = _object(_manifest(root))
                    version = meta.get("version")
                    if version is not None:
                        _name(version)
                    key = _name(plugin.name) + "@" + _name(market.name)
                    item = {"version": version, "source": "configured" if key in configured else "client"}
                    item.update(configured.get(key, {}))
                    directories = sorted(p.parent.relative_to(root).as_posix()
                                         for p in _files(root) if p.name == "SKILL.md")
                    if directories:
                        item["skill_directories"] = directories
                    plugins[key], roots[key] = item, root
        for key, value in configured.items():
            if key not in plugins:
                plugins[key] = {"version": None, "source": "configured", **value}
        synced = _check(home / ".agents/skills/synced")
        account = sorted({_name(p.parent.name) for p in _files(synced) if p.name == "SKILL.md"})
        overrides = {}
        entries = config.get("skills", {}).get("config", [])
        if not isinstance(entries, list):
            raise ValueError(ERROR)
        for entry in entries:
            if (not isinstance(entry, dict) or not isinstance(entry.get("path"), str)
                    or type(entry.get("enabled")) is not bool):
                raise ValueError(ERROR)
            path = Path(entry["path"])
            if path.is_relative_to(synced):
                _check(path)
                name = _name(path.parent.name if path.name == "SKILL.md" else path.name)
                if name in overrides and overrides[name] != entry["enabled"]:
                    raise ValueError(ERROR)
                overrides[name] = entry["enabled"]
        personal = sorted(set(_skills(home / ".agents/skills")) | set(_skills(codex / "skills")))
        skills = {"user": personal, "system": _skills(codex / "skills/.system"),
                  "account_synced": account, "account_enabled_overrides": dict(sorted(overrides.items()))}
        result = {"machine/extensions.json": _json({"plugins": plugins, "skills": skills})}
        if PLUGIN in roots:
            version = plugins[PLUGIN]["version"]
            if version not in {"2.12.0", "2.14.2"}:
                raise ValueError(ERROR)
            result.update(_template(home, codex, roots[PLUGIN], version))
        return result
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError):
        raise ValueError(ERROR) from None
