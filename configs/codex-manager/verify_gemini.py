"""Check the restored local Codex and Antigravity routing. Only the main session runs --trial."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import tempfile
import tomllib

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from restore_github import HELPERS, PINS, RestoreError  # noqa: E402

PLUGIN = "antigravity-mcp@pymodel-antigravity-mcp"
MARKET = PLUGIN.split("@")[1]
TIERS = ("low", "medium", "high", "xhigh")
MODEL = "gemini-4-neon-medium"
LIMITS = ("只用内置文件工具浏览、搜索、读取和编辑，不调用 Bash、Shell 或终端，不运行命令或测试。"
          "需要执行的命令请列出并交回主会话。")


def command(cwd, *args, prompt=None, timeout=120):
    proc = subprocess.run(args, cwd=cwd, input=prompt or "", text=True,
                          capture_output=True, timeout=timeout)
    if proc.returncode:
        raise RestoreError(f"{Path(args[0]).name} {args[1]} 失败（退出码 {proc.returncode}）。")
    return proc.stdout


def verify_client(root, binary):
    listing = json.loads(command(root, binary, "plugin", "list", "--marketplace", MARKET, "--json"))
    if not any(p.get("pluginId") == PLUGIN and p.get("enabled") is True
               and p.get("installed") is True and p.get("version") == "2.14.2"
               for p in listing["installed"]):
        raise RestoreError("Codex 未启用匹配的 Antigravity 插件。")
    command(root, binary, "app-server", "--strict-config", "--print-startup-config")
    items = json.loads(command(root, binary, "debug", "prompt-input", "--", "Check configuration"))
    texts = [(item.get("role"), part.get("text", "")) for item in items
             for part in item.get("content", [])]
    instructions = "\n".join(t for role, t in texts if role == "user")
    skills = {line.split(":")[1] for role, t in texts if role == "developer"
              for line in t.splitlines() if line.startswith("- antigravity-mcp:")}
    if not all(term in instructions for term in ("BEGIN CODEX AUTOMATIC MODEL ROUTING",
                                                  MODEL, LIMITS, "codex-routing-metrics")):
        raise RestoreError("新会话没有加载完整的 Gemini 派工规则。")
    if not {"antigravity-mcp", "antigravity-mcp-routing"}.issubset(skills):
        raise RestoreError("新会话没有加载两项 Antigravity Skill。")
    print(f"已验证 {binary} 的启动配置、全局派工规则、插件版本和 Skill。", flush=True)


def check(root, tools):
    helpers = [tools / Path(rel).name for rel in HELPERS]
    if any(p.is_symlink() or not p.is_file() or not os.access(p, os.X_OK) for p in helpers):
        raise RestoreError("缺少已恢复的可执行派工工具。")
    if hashlib.sha256(b"".join(hashlib.sha256(p.read_bytes()).digest() for p in helpers)).hexdigest() != PINS[HELPERS]:
        raise RestoreError("派工工具与已核对的版本不符。")
    codex = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    cfg = tomllib.loads((codex / "config.toml").read_text())
    if cfg.get("projects", {}).get(str(root), {}).get("trust_level") != "trusted":
        raise RestoreError("请在 Codex 中核对并信任当前项目根目录，再重新验证。")
    candidates = [Path.home() / ".local/bin/codex"]
    candidates.extend(Path(p) / "codex" for p in os.get_exec_path() if os.path.isabs(p))
    desktop = Path("/usr/lib/chatgpt/resources/codex")
    cli = next((p for p in candidates if p.is_file() and os.access(p, os.X_OK)), None)
    binaries = [cli] if cli else []
    if desktop.is_file() and not any(p.samefile(desktop) for p in binaries):
        binaries.append(desktop)
    if not binaries:
        raise RestoreError("找不到本机 Codex。")
    for binary in binaries:
        verify_client(root, binary)
    status = json.loads(command(root, helpers[0], "agy_status"))
    tiers = [t for t in TIERS if t in status.get("tiers", [])]
    print("Antigravity MCP 已连接。可用档位 " + (", ".join(tiers) or "未查到"), flush=True)
    if not status.get("inventory_available") or len(tiers) != len(TIERS):
        raise RestoreError("请核对目标机 agy 登录、账号模型权限和网络，然后重新检查。")


def valid_answer(work, source, expected):
    answer = work / "result.json"
    sample = work / "input.json"
    if ({p.name for p in work.iterdir()} != {".git", sample.name, answer.name}
            or sample.is_symlink() or not sample.is_file() or sample.read_bytes() != source
            or answer.is_symlink() or not answer.is_file() or answer.stat().st_size > 1024):
        return False
    try:
        result = json.loads(answer.read_bytes())
        return result == expected and type(result["sum"]) is int
    except ValueError:
        return False


def reconcile(work, helper, runs):
    """After a lost response, inspect the existing record. Never launch another job."""
    try:
        history = json.loads(command(work, helper, "list_runs"))["runs"]
        pending = [record for record in history if record.get("cwd") == str(work)
                   and record.get("run_id") not in runs]
        if len(pending) != 1:
            return False
        record = pending[0]
        rid = record["run_id"]
        if not re.fullmatch(r"run_[a-zA-Z0-9_-]+", rid) or record.get("model") != MODEL:
            return False
        print(f"核对已有演练 {rid}，不重复派工。", flush=True)
        detail = json.loads(command(work, helper, "get_run", rid))["record"]
        if (f"run: {rid}" not in detail or record.get("stop_confirmed") is False
                or record.get("state") not in ("completed", "failed", "cancelled", "timed_out")):
            return False
        runs.append(rid)
        return True
    except (RestoreError, KeyError, ValueError, TypeError, OSError, subprocess.TimeoutExpired):
        return False


def trial(root, tools):
    """Use one registered empty worktree. Keep every uncertain run for manual reconciliation."""
    helper, metrics = (tools / Path(rel).name for rel in HELPERS)
    base = Path(tempfile.mkdtemp(prefix="codex-gemini-check-"))
    work = base / "sample"
    git = ["git", "-c", "core.hooksPath=/dev/null", "worktree"]
    command(root, *git, "add", "--quiet", "--orphan", "-b", base.name, work)
    print(f"临时工作树 {work}", flush=True)
    task = None
    runs = []
    awaiting_reply = False
    outcome, first = "blocked", "unknown"
    try:
        status = json.loads(command(work, helper, "agy_status"))
        if status.get("active_here") != [] or "medium" not in status.get("tiers", []):
            raise RestoreError("演练工作树繁忙或 medium 不可用。")
        values = [secrets.randbelow(100) + 1 for _ in range(3)]
        sample = {"label": secrets.token_hex(6), "values": values}
        source = json.dumps(sample).encode()
        (work / "input.json").write_bytes(source)
        expected = {"label": sample["label"], "sum": sum(values)}
        command(work, metrics, "summary", "test", "--brief", "--trial")
        task = command(work, metrics, "start", "test", "gemini", "--tier", "medium",
                       "--reason", "使用合成输入和单文件结果验证常规测试派工与回读。", "--trial").strip()
        print(f"演练登记 {task}", flush=True)
        prompt = ("只读取当前目录的 input.json。只新建 result.json，写入 JSON 对象，仅含原样复制的 "
                  "label 和整数数组 values 的总和 sum。不要修改其他文件，不访问其他目录，不再委派。")
        session = None
        for attempt in range(2):
            action = ["follow_up", session] if attempt else ["delegate", "--tier", "medium"]
            awaiting_reply = True
            report = json.loads(command(work, helper, *action, prompt=prompt + LIMITS, timeout=3800))
            run = report["run"]
            if not re.fullmatch(r"run_[a-zA-Z0-9_-]+", run["run_id"]):
                raise RestoreError("未取得有效的派工记录。")
            if (run.get("state") != "completed" or run.get("cwd") != str(work)
                    or run.get("model") != MODEL or not run.get("session_id")
                    or run.get("tool") != action[0] or run.get("lane") != "write"
                    or run["run_id"] in runs or run.get("stop_confirmed") is False
                    or (attempt and (run["session_id"] != session or run.get("resumed") is not True))):
                raise RestoreError("派工结果的终态、工作树、模型或会话不匹配。")
            runs.append(run["run_id"])
            awaiting_reply = False
            session = run["session_id"]
            print(f"已完成 {runs[-1]}，会话 {session}，模型 {MODEL}。", flush=True)
            correct = valid_answer(work, source, expected)
            if not attempt:
                first = "pass" if correct else "fail"
            if correct:
                outcome = "pass"
                break
            outcome = "fail"
            if ({p.name for p in work.iterdir()} - {".git", "input.json", "result.json"}
                    or (work / "result.json").is_symlink() or (work / "input.json").is_symlink()
                    or (work / "input.json").read_bytes() != source):
                raise RestoreError("演练超出文件范围，停止写入。")
            prompt = ("result.json 验收失败。仅修正此文件，输出只含原始 label 和 values 整数总和 "
                      "sum 的 JSON 对象。不得访问其他目录或委派。")
    finally:
        if task and awaiting_reply and not reconcile(work, helper, runs):
            print("未确认派工终态，保留演练登记，不重复派发。", file=sys.stderr)
        elif task:
            command(work, metrics, "finish", task, outcome, "--first", first,
                    "--repairs", str(max(0, len(runs) - 1)),
                    *(piece for rid in runs for piece in ("--run", rid)))
        if outcome != "pass":
            print("保留演练目录。请先核对 list_runs、get_run 和实际文件，避免重复派工。", file=sys.stderr)
    if outcome != "pass":
        raise RestoreError("Gemini 的文件结果未通过独立验收。")
    (work / "result.json").unlink()
    (work / "input.json").unlink()
    command(root, *git, "remove", work)
    base.rmdir()
    print("已核对 Gemini 真实派工的终态和文件结果，演练记录已结项。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trial", action="store_true", help="main session only: submit a synthetic Gemini task")
    args = parser.parse_args()
    tools = Path.home() / ".local/bin"
    try:
        check(ROOT, tools)
        if args.trial:
            trial(ROOT, tools)
        else:
            print("仅检查连接和档位，未提交模型任务。")
    except RestoreError as exc:
        print(f"验证停止。{exc}", file=sys.stderr)
        return 1
    except (KeyError, TypeError, AttributeError, ValueError, OSError, subprocess.TimeoutExpired):
        print("验证未完成，请检查当前环境、操作阶段和派工记录。", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    os.umask(0o077)
    sys.exit(main())
