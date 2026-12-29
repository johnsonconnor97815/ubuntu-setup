#!/usr/bin/env python3
"""Isolated synthetic acceptance only; never reads or writes personal settings."""
from __future__ import annotations
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import runpy
import secrets
import sys
from tempfile import TemporaryDirectory
import tomllib
from unittest.mock import patch

host = runpy.run_path(str(Path(__file__).with_name("manager-recovery.py")))
from recovery_core import Recovery, CHECK, CONFIGS, VAULT, VERSION, digest, enc
from recovery_github import GitHubError
from recovery_setup import OwnerSetup

TOKEN = "fixture-offline-do-not-use-264"
AGY = ".gemini/antigravity-cli/settings.json"
CODEX = ".codex/config.toml"
PI = ".pi/agent"
EXCLUDED = "synthetic-not-for-backup"


def put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text(json.dumps(value) if isinstance(value, dict) else value, encoding="utf-8")
    path.chmod(0o600)


def seed(home):
    put(home / AGY, {"editorMode": "vim", "modelProvider": "custom", "model": "demo",
                     "baseUrl": "https://api.example.invalid/v1", "apiKey": TOKEN, "authToken": EXCLUDED})
    put(home / CODEX, f'''model = "gpt-6.1-sol"
[mcp_servers.synthetic]
url = "https://mcp.example.invalid/v1"
http_headers = {{ "x-api-key" = "{TOKEN}" }}
[model_providers.synthetic]
name = "Synthetic"
base_url = "https://provider.example.invalid/v1"
wire_api = "responses"
http_headers = {{ "Authorization" = "Bearer {TOKEN}" }}
''')
    put(home / ".codex/auth.json", {"access_token": EXCLUDED})
    put(home / PI / "settings.json", {"defaultProvider": "custom", "defaultModel": "demo"})
    put(home / PI / "models.json", {"providers": {"custom": {"api": "openai-responses", "apiKey": TOKEN,
        "baseUrl": "https://api.example.invalid/v1", "models": [{"id": "demo", "contextWindow": 32000}]}}})
    put(home / PI / "auth.json", {"custom": {"type": "api_key", "key": TOKEN},
                                  "excluded": {"type": "oauth", "access": EXCLUDED}})


def verify(home):
    def read(path):
        return json.loads((home / path).read_bytes())
    agy = read(AGY)
    codex = tomllib.loads((home / CODEX).read_text(encoding="utf-8"))
    assert agy["apiKey"] == TOKEN and agy["editorMode"] == "vim" and agy["baseUrl"] == "https://api.example.invalid/v1"
    assert codex["model_providers"]["synthetic"]["http_headers"]["Authorization"] == "Bearer " + TOKEN
    assert codex["mcp_servers"]["synthetic"]["http_headers"]["x-api-key"] == TOKEN
    assert read(PI + "/settings.json")["defaultModel"] == "demo"
    assert read(PI + "/models.json")["providers"]["custom"]["apiKey"] == TOKEN
    assert read(PI + "/auth.json")["custom"]["key"] == TOKEN
    assert not (home / ".codex/auth.json").exists()
    for path in home.rglob("*"):
        if path.is_file():
            assert EXCLUDED.encode() not in path.read_bytes()
            assert path.name not in {"vault.key", "vault.dpapi", "hosts.yml"}


@contextmanager
def fresh_home():
    # The owner CLI for explicit fixture setup/readback uses only its existing GitHub login.
    # Real device authorization mode discards even this location.
    with TemporaryDirectory(prefix="agent-recovery-acceptance-") as temp:
        home = Path(temp).resolve()
        env = {"HOME": temp, "USERPROFILE": temp, "PATH": os.environ["PATH"], "LANG": "C.UTF-8",
               "APPDATA": str(home / "AppData/Roaming"), "LOCALAPPDATA": str(home / "AppData/Local")}
        if os.name == "nt":
            env["SYSTEMROOT"] = os.environ["SYSTEMROOT"]
        with patch.dict(os.environ, env, clear=True):
            assert Path.home().resolve() == home and not list(home.iterdir())
            yield home


class FixtureOwner(OwnerSetup):
    """Independent readback with existing owner session, NOT an App permission test."""
    def __init__(self, mode):
        self.mode = mode
        self.location = os.environ.get("GH_CONFIG_DIR") or str(
            Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "gh")
        self.bus = {key: os.environ[key] for key in ("XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS") if key in os.environ}
        super().__init__()

    def _api(self, path, body=None, *, missing=False):
        with patch.dict(os.environ, dict(self.bus, GH_CONFIG_DIR=self.location)):
            return super()._api(path, body, missing=missing)

    def check(self, config, vault, role):
        if config != CHECK or vault != VAULT or role != ("setup" if self.mode == "seed" else "restore"):
            raise RuntimeError("fixture scope")
        super().check(config, vault, "setup")

    def write(self, repo, path, data, expected_sha):
        if self.mode != "seed" or TOKEN.encode() in data or EXCLUDED.encode() in data:
            raise RuntimeError("fixture output refused")
        return super().write(repo, path, data, expected_sha)


def device_login(role, client_id):
    return host["cli"].login(argparse.Namespace(action=role, client_id=client_id))


def verify_scope(store, role):
    # Metadata only. Never read or write files from the personal repositories.
    for config in (*CONFIGS.values(), CHECK):
        store.check(config, VAULT, role)
    print(role, "verified selected repositories and Contents permissions", flush=True)


def verify_read_only(store):
    # Exercise GitHub's own permission check for a new, non-secret test marker.
    # This deliberately targets only CHECK and never overwrites an existing file.
    path = f"{VERSION}/{CHECK}/probes/{secrets.token_hex(16)}"
    try:
        store._api("PUT", f"/repos/{store.owner}/{CHECK}/contents/{path}",
                   payload={"message": "Recovery permission test", "content": enc(b"test\n")})
    except GitHubError as error:
        if error.status != 403:
            raise
    else:
        raise RuntimeError("restore unexpectedly wrote a marker to the acceptance repository")
    assert store.read(CHECK, path) is None
    print("restore PUT to acceptance repo returned HTTP 403, marker absent", flush=True)


def publish_fixtures(store, writers):
    verify_scope(store, "backup")
    for name, writer in writers.items():
        with host["adapter_for"](name) as adapter:
            op = Recovery(store, name, acceptance=True)
            # This exact synthetic share was just read with the restore App.
            path = op._pair_path(writer.key_id)
            if store._api("GET", f"/repos/{store.owner}/{VAULT}/contents/{path}", missing=True) is not None:
                raise RuntimeError("backup can read the fixture share")
            print(name, "backup GET vault and known share returned HTTP 404", flush=True)
            revision, _ = op.save(adapter, writer=writer, apply=True)
            print(name, "backup written and read back", revision, flush=True)


def execute(args):
    if not __debug__:
        raise SystemExit("Assertions are required")
    host["preflight"]()
    store = FixtureOwner(args.mode) if args.mode in {"seed", "readback"} else None
    writers = {}
    try:
        with fresh_home() as home:
            if args.mode == "seed":
                seed(home)
            if store is None:
                store = device_login("restore", args.client_id)
                verify_scope(store, "restore")
                if args.mode == "roundtrip":
                    verify_read_only(store)
            for name in host["NAMES"]:
                with host["adapter_for"](name) as adapter:
                    op = Recovery(store, name, acceptance=True)
                    if args.mode == "seed":
                        if store.check(CHECK, VAULT, "setup") is None and store.read(CHECK, op.current):
                            print(name, "existing fixture preserved", flush=True)
                            continue
                        revision, _ = op.save(adapter, setup=True, apply=True)
                        print(name, "published", revision, flush=True)
                    else:
                        before = sorted(home.rglob("*"))
                        plan, _ = op.restore(adapter, apply=False)
                        assert sorted(home.rglob("*")) == before
                        _, writer = op.restore(adapter, apply=True, plan=plan)
                        if args.mode == "roundtrip":
                            writers[name] = writer
                        print(name, "verified and applied", digest(store.read(CHECK, op.current)[0]), flush=True)
            if args.mode != "seed":
                verify(home)
                print("PASS 3 clean-home restores; provider, MCP and Pi static-key matches; no OAuth/session/keyfile", flush=True)
        if args.mode == "roundtrip":
            owner = store.owner
            store.close()
            # A fresh backup login gets only the fixture signers, never a decrypting credential.
            with fresh_home() as clean:
                seed(clean)
                store = device_login("backup", args.backup_client_id)
                if store.owner != owner:
                    raise RuntimeError("backup account mismatch")
                publish_fixtures(store, writers)
                print("PASS backup isolation and 3 synthetic backups", flush=True)
    finally:
        if store:
            store.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=["seed", "readback", "device", "roundtrip"])
    parser.add_argument("--client-id", help="override the public restore App client ID")
    parser.add_argument("--backup-client-id", help="override the public backup App client ID for roundtrip")
    execute(parser.parse_args())
