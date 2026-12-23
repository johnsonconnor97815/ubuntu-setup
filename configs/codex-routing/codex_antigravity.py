#!/usr/bin/python3 -I
"""Use the installed Antigravity MCP from a Codex thread missing its tool catalog."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tomllib


CODEX = "/usr/lib/chatgpt/resources/codex"
PLUGIN = "antigravity-mcp@pymodel-antigravity-mcp"
SERVER = "antigravity"
TOOLS = {"delegate", "follow_up", "get_run", "list_runs"}


def linked_project(cwd):
    """Resolve a registered worktree, never just an arbitrary .git pointer."""
    def metadata(path):
        if path.is_symlink() or not path.is_file() or path.stat().st_size > 65536:
            raise ValueError("invalid Git metadata")
        value = path.read_text().strip()
        if not value or "\n" in value:
            raise ValueError("invalid Git metadata")
        return value

    try:
        line = metadata(cwd / ".git")
        if not line.startswith("gitdir: "):
            return None
        entry = cwd / line[8:]
        if entry.is_symlink() or not entry.is_dir():
            return None
        entry = entry.resolve(strict=True)
        common = entry.parent.parent
        if entry.parent.name != "worktrees" or common.name != ".git":
            return None
        if not (common / "HEAD").is_file() or not (entry / "HEAD").is_file():
            return None
        if (entry / metadata(entry / "commondir")).resolve(strict=True) != common:
            return None
        backlink = entry / metadata(entry / "gitdir")
        if backlink.name != ".git" or backlink.parent.resolve(strict=True) != cwd:
            return None
        return common.parent
    except (OSError, ValueError, RuntimeError):
        return None


def check_config(home, cwd):
    cfg = tomllib.loads((home / "config.toml").read_text())
    if cfg.get("plugins", {}).get(PLUGIN, {}).get("enabled") is not True:
        raise RuntimeError("Antigravity MCP 未显式启用")
    # Never let thread/start grant trust to a new project as a side effect.
    projects = cfg.get("projects", {})
    trust = projects.get(str(cwd), {}).get("trust_level")
    if trust is None:
        main = linked_project(cwd)
        if main is not None:
            trust = projects.get(str(main), {}).get("trust_level")
    if trust != "trusted":
        raise RuntimeError("请在 Codex 已信任的项目根目录或其已登记的 Git 工作树根目录执行")


@contextmanager
def connection(cwd):
    """One stdio server per command. Never start a model turn or accept approvals."""
    proc = subprocess.Popen(
        [CODEX, "app-server", "--listen", "stdio://"], cwd=cwd,
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, encoding="utf-8",
    )
    seq = 0

    def send(msg):
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()

    def rpc(method, params):
        nonlocal seq
        seq += 1
        send({"id": seq, "method": method, "params": params})
        for line in proc.stdout:
            msg = json.loads(line)
            if "method" in msg:
                if "id" in msg:
                    raise RuntimeError(f"需要客户端处理 {msg['method']}，已停止")
                continue
            if msg.get("id") == seq:
                if "error" in msg:
                    raise RuntimeError(f"{method} {msg['error']['message']}")
                return msg["result"]
        raise RuntimeError(f"{method} 未收到结果")

    try:
        rpc("initialize", {"clientInfo": {"name": "codex_antigravity", "version": "1.0"},
                           "capabilities": {"experimentalApi": True}})
        send({"method": "initialized", "params": {}})
        tid = rpc("thread/start", {"cwd": str(cwd), "ephemeral": True})["thread"]["id"]
        rows = rpc("mcpServerStatus/list", {"threadId": tid, "serverName": SERVER})["data"]
        if len(rows) != 1 or not available(rows[0]):
            raise RuntimeError("当前项目没有已连接的本地 Antigravity MCP 插件或缺少所需工具")

        def call(tool, **args):
            reply = rpc("mcpServer/tool/call", {
                "threadId": tid, "environmentId": "local", "server": SERVER,
                "tool": tool, "arguments": args,
            })
            text = "\n".join(item["text"] for item in reply["content"] if item["type"] == "text")
            if reply.get("isError"):
                raise RuntimeError(text or f"{tool} 失败")
            return text, reply.get("structuredContent", {})

        yield call
    finally:
        signal.alarm(0)
        try:
            proc.stdin.close()
        except BrokenPipeError:
            pass
        try:
            proc.wait(timeout=6)
        except subprocess.TimeoutExpired:
            proc.terminate()
            proc.wait(timeout=5)
        proc.stdout.close()


def available(server):
    return (server.get("name") == SERVER and server.get("pluginId") == PLUGIN
            and server.get("environmentId") == "local"
            and server.get("runtimeStatus") == "connected"
            and TOOLS.issubset(server.get("tools", {})))


def execute(call, cwd, tool, identifier, prompt):
    def history():
        _, result = call("list_runs", cwd=str(cwd), limit=200)
        return [run for run in result["runs"] if run.get("cwd") == str(cwd)]

    if tool == "list_runs":
        return {"runs": history()}
    if tool == "get_run":
        if not any(r["run_id"] == identifier for r in history()):
            raise RuntimeError("当前目录的近期记录中没有该 run_id")
        return {"record": call(tool, run_id=identifier)[0]}

    args = {"cwd": str(cwd), "write": True, "sandbox": True, "background": False}
    if tool == "follow_up":
        if not any(r.get("session_id") == identifier for r in history()):
            raise RuntimeError("当前目录的近期记录中没有该 session_id")
        args.update(session_id=identifier, question=prompt)
    else:
        args.update(prompt=prompt)
    # The plugin stops in-flight workers on disconnect. Wait in the foreground.
    text, _ = call(tool, **args)
    match = re.search(r"\brun: (run_[a-zA-Z0-9_-]+)\b", text.partition("\n")[0])
    if not match:
        raise RuntimeError("无法从插件回复头确认 run_id")
    run = next((r for r in history() if r["run_id"] == match[1]), None)
    if not run or run.get("state") != "completed" or not run.get("session_id"):
        raise RuntimeError(f"未确认 {match[1]} 成功完成")
    if tool == "follow_up" and (run["session_id"] != identifier or run.get("resumed") is not True):
        raise RuntimeError(f"{match[1]} 未确认续接原会话")
    return {"run": run, "report": text}


def timed_out(*_):
    raise TimeoutError("等待 Codex 或插件超时")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tool", choices=sorted(TOOLS))
    parser.add_argument("identifier", nargs="?", help="follow_up 用 session_id，get_run 用 run_id")
    args = parser.parse_args()
    if (args.tool in ("follow_up", "get_run")) != (args.identifier is not None):
        parser.error("仅 follow_up 和 get_run 需要一个 ID")
    prompt = ""
    if args.tool in ("delegate", "follow_up"):
        if sys.stdin.isatty() or not (prompt := sys.stdin.read().strip()):
            parser.error("请从标准输入提供任务说明")
    cwd = Path.cwd()
    home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    check_config(home, cwd)
    signal.signal(signal.SIGALRM, timed_out)
    signal.alarm(90)
    with connection(cwd) as call:
        signal.alarm(3750 if prompt else 90)
        result = execute(call, cwd, args.tool, args.identifier, prompt)
        print(json.dumps(result, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, ValueError, KeyError, subprocess.TimeoutExpired, KeyboardInterrupt) as error:
        sys.exit(f"{error}\n如已派工，先用 list_runs、get_run 和文件差异核实状态，不要重复派工。")
