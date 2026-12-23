"""Validate the portable Pi preferences without reading a user profile."""

import json
from pathlib import Path
import re
import sys


PROFILE = Path(__file__).with_name("profile.json")
IDENTIFIER = re.compile(r"[\w@][\w.@+:-]*(?:/[\w@][\w.@+:-]*)*")
EXTENSION = re.compile(
    r"npm:(?:@[\w.-]+/)?[\w-][\w.-]*(?:@[\w.+-]+)?"
    r"|git:[\w.-]+/[\w.-]+/[\w.-]+(?:@[\w.+/-]+)?"
    r"|repo:configs/[\w-]+"
)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("配置方案有重复字段")
        result[key] = value
    return result


def check(condition, section):
    if not condition:
        raise ValueError(f"请核对 {section} 的字段和取值，不要保存隐私数据")


def parse_profile(text):
    """Read the approved preference fields without echoing input in diagnostics."""
    data = json.loads(text, object_pairs_hook=unique_object)
    check(
        isinstance(data, dict)
        and set(data) == {"version", "shared", "extensions", "cli", "desktop"},
        "profile",
    )
    check(type(data["version"]) is int and data["version"] == 1, "version")
    shared, extensions = data["shared"], data["extensions"]
    cli, desktop = data["cli"], data["desktop"]
    check(
        isinstance(shared, dict)
        and set(shared) <= {"defaultProvider", "defaultModel", "defaultThinkingLevel"},
        "shared",
    )
    check(("defaultProvider" in shared) == ("defaultModel" in shared), "shared")
    for key in ("defaultProvider", "defaultModel"):
        if key in shared:
            value = shared[key]
            check(isinstance(value, str) and IDENTIFIER.fullmatch(value), key)
    if "defaultThinkingLevel" in shared:
        check(
            shared["defaultThinkingLevel"]
            in ("off", "minimal", "low", "medium", "high", "xhigh", "max"),
            "defaultThinkingLevel",
        )

    check(isinstance(extensions, list), "extensions")
    for source in extensions:
        check(
            isinstance(source, str)
            and EXTENSION.fullmatch(source)
            and ".." not in source
            and not source.endswith("/"),
            "extensions",
        )
    check(len(set(extensions)) == len(extensions), "extensions")

    check(isinstance(cli, dict) and set(cli) == {"keybindings"}, "cli")
    bindings = cli["keybindings"]
    check(isinstance(bindings, dict), "keybindings")
    for action, value in bindings.items():
        check(re.fullmatch(r"(app|tui)\.[\w.-]+", action), "keybindings")
        keys = [value] if isinstance(value, str) else value
        check(
            isinstance(keys, list)
            and all(
                isinstance(key, str) and re.fullmatch(r"\S{1,64}", key) for key in keys
            ),
            "keybindings",
        )

    check(
        isinstance(desktop, dict) and set(desktop) <= {"language", "theme"}, "desktop"
    )
    if "language" in desktop:
        check(desktop["language"] in ("zh", "en", "ru", "ja"), "language")
    if "theme" in desktop:
        check(desktop["theme"] in ("system", "light", "dark"), "theme")
    return data


def validate(text):
    data = parse_profile(text)
    return (
        len(data["shared"]),
        len(data["extensions"]),
        len(data["cli"]["keybindings"]),
        len(data["desktop"]),
    )


if __name__ == "__main__":
    try:
        counts = validate(PROFILE.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError):
        sys.exit("无法读取配置方案，请检查文件及 JSON 格式")
    except ValueError as error:
        sys.exit(str(error))
    print("共享设置 %d 项，扩展 %d 项，快捷键 %d 项，桌面偏好 %d 项。" % counts)
    if not any(counts):
        print("方案为空，无需恢复。")
