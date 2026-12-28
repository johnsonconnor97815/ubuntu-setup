"""Translate the Ubuntu CLI's observations for the shared research rules."""
import json
from pathlib import Path
import sys

scripts = Path(__file__).resolve().parents[1] / "modules/codex-manager/skills/codex-research-setup/scripts"
sys.path.insert(0, str(scripts))
from research_rules import SetupError, rules_candidate, server_valid


def plan(entries, active, home):
    for entry in entries:
        raw = entry["text"]
        try:
            updated = rules_candidate(None if raw is None else raw.encode(), entry["path"] == active,
                                      Path(home), allow_legacy=True)
        except SetupError:
            entry["action"] = "conflict"
            continue
        after = updated.decode() if updated is not None else None
        action = "skip" if raw == after else "append" if not raw or after.startswith(raw) else "replace"
        entry.update(action=action, after=after)
    return entries


def valid(name, entry):
    transport = entry.get("transport") or {}
    if (entry.get("name") != name or entry.get("enabled") is not True or
            transport.get("type") != "streamable_http" or entry.get("enabled_tools") is not None):
        return False
    return server_valid(name, {"url": transport.get("url"), "disabled_tools": entry.get("disabled_tools") or []})


if __name__ == "__main__":
    # Instructions and OAuth parameters stay on stdin, never in process arguments.
    try:
        data = json.load(sys.stdin)
        if sys.argv[1] == "server":
            sys.exit(0 if valid(sys.argv[2], data) else 1)
        print(json.dumps(plan(data, *sys.argv[2:]), ensure_ascii=False))
    except (ValueError, AttributeError, KeyError, TypeError, OSError):
        sys.exit("Research configuration could not be validated.")
