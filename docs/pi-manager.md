# Pi 管理 Agent

[`pi-manager`](../.codex/agents/pi-manager.toml) 是 `ubuntu-setup` 项目内的 [Codex 自定义 Agent](https://learn.chatgpt.com/docs/agent-configuration/subagents#custom-agents)，负责 Pi CLI 和 Pi Desktop（`justhil/pi-app`）的安装、升级、配置和排障，以及 Pi CLI 重置。它随仓库维护，仅供 Codex 使用，不安装到用户全局目录。

在本项目的 Codex 会话中可以直接说「请让 pi-manager 检查 Pi 的配置来源，只读检查，不启动 Pi」，也可以要求「预览个人配置方案在这台机器上会改什么」。

## 调用方式

| 入口 | 谁处理 |
| --- | --- |
| Codex 中的 Pi CLI、Pi Desktop 管理请求或 `$pi-reset` | [项目指令](../AGENTS.md)要求主会话把任务交给 `pi-manager`，由主会话复核结果。 |
| Pi 中的 `/skill:pi-reset` | 直接读独立 Skill，只预览。退出 Pi 后才能从普通终端执行重置。 |
| Claude Code 中的 `pi-reset` | 直接读同一份 Skill，不依赖 Codex。 |
| 终端中的 [`./pi-reset`](../pi-reset) | 直接运行现有脚本，默认只预览。 |

主会话用 `agent_type="pi-manager"` 和 `fork_turns="none"` 委派，把本次目标、操作范围、已获授权和禁止事项一并传入。这样无需继承父会话历史，也能用于临时会话。若 Codex 当前会话未加载这个角色，或用户要求直接办理，主会话沿用同一份流程。已接手的 Agent 不再转派。委派前后保持同一项授权，主会话和 Agent 不得分别执行一次重置。

## 先判断影响范围

先读[系统变更与验证细则](system-change-policy.md)。只读查询不启动客户端，不展示凭证、会话正文或整份配置。修改前明确目标用户、主机、项目、预期行为和恢复方式。普通配置先备份原文件并记录权限，最小化合并，校验后写入。恢复前保护后续修改。

[Pi Desktop 0.8.4](https://github.com/justhil/pi-app/blob/v0.8.4/README.md) 默认与终端版共用 `~/.pi/agent/` 下的登录、模型设置、会话和扩展。先核对两端实际使用的目录、工作项目和运行环境。不同用户、自定义目录、远程环境或桌面沙箱可能使用不同数据。不能仅凭名称相同就把两份配置相互覆盖。

### 修改共享配置

用户已要求普通配置变更且未限定客户端时，确认两端共用该设置后，主会话先说明两端都会受到影响，由一名执行者备份并修改一次，无需为共享本身再次确认。分别核对两端的实际结果。此规则不授权重置、删除数据、终止进程或额外的计费请求。

| 用户要求或实际情况 | 处理方式 |
| --- | --- |
| 「把 Pi 的默认模型改成 X」，两端共用同一项默认设置 | 修改共享默认值一次，分别核对 CLI 与 Desktop 新会话的默认模型。保留已有会话和项目的独立选择。 |
| 「只改桌面版」，但目标设置由两端共用 | 查找桌面版独立选项。若无法单独实现，告知限制，获得扩大范围的授权前不改共享项。 |
| 两端使用不同目录，或项目、会话覆盖了默认值 | 先说明差异。只改已明确指定的设置，不主动同步目录、复制凭证或覆盖项目配置。目标仍不清楚时再问。 |
| 已写入设置，一端无法启动或尚未加载 | 报告每端已验证到哪一步和缺少的证据。先检查覆盖项、实际 SDK 与重载状态，不为此重复写入共享配置。 |

## Pi 个人配置方案

[`configs/pi-manager/profile.json`](../configs/pi-manager/profile.json) 记录重装或换机后希望恢复的偏好。它由 Agent 解读，不能直接覆盖 Pi 的配置文件。只保存已选定的非敏感项。空对象、空扩展清单和未指定的偏好均保留目标机现状。不要按当前机器、历史记录或仓库中已有的示例猜测偏好。

**日常调整只改目标机。** 只有用户明确要求把指定偏好记进方案或供换机复用时，才更新仓库。两端共用配置、验证通过或设置为默认值，都不表示用户要求保存到方案。

| 用户怎么说 | 目标机 | 仓库方案 |
| --- | --- | --- |
| 「把 Pi 的默认模型改成 X」 | 按共享配置规则修改和验证 | 不改，不额外询问是否保存 |
| 「把当前默认模型记进方案」 | 只核对当前默认值，不改设置 | 只保存对应的提供方和模型标识 |
| 「改成 X，换机也用」 | 修改并验证 | 保存明确指定的偏好，分别报告两处的结果 |
| 「预览恢复方案」 | 只读比较 | 不改 |
| 「恢复方案到本机」 | 按下文的恢复流程处理 | 不把本机差异写回方案 |

| 方案字段 | 含义和恢复位置 |
| --- | --- |
| `shared` | [用户设置](https://github.com/earendil-works/pi/blob/v1.11.0/packages/coding-agent/docs/settings.md)中的 `defaultProvider` 与 `defaultModel` 成对记录。可单独指定 `defaultThinkingLevel`。只改这几个选定字段，不迁移提供方凭证。 |
| `extensions` | 需要保留的扩展来源列表。支持 [Pi 包](https://github.com/earendil-works/pi/blob/v1.11.0/packages/coding-agent/docs/packages.md)的 npm 或 Git 标识，以及 `repo:configs/目录名` 形式的仓库资源引用。由 Agent 核对来源、版本、代码、依赖和现有安装。补齐缺项，同一扩展明确指定版本时先准备回退，再按受支持的方式切换版本。保留未列出的扩展。仓库引用按相应目录的部署说明处理，不直接当作 Pi 包名。 |
| `cli.keybindings` | [CLI 快捷键](https://github.com/earendil-works/pi/blob/v1.11.0/packages/coding-agent/docs/keybindings.md)按动作合并进用户的 `keybindings.json`。一个动作可对应单键或按键列表。单个动作的 `[]` 表示明确禁用该动作的快捷键，区别于整个映射为空。 |
| `desktop` | Pi Desktop 0.8.4 的界面语言 `language` 和主题 `theme`，按实际版本支持的设置恢复。保留窗口位置、最近项目和其他私有状态。 |

**保存**。只提取选定字段，先筛除敏感值，再写入方案。不要复制 `auth.json`、整份 `models.json`、桌面存储、会话、个人路径、密钥、环境变量值或执行命令。仓库中的 [Strata 模板](../configs/pi-strata/README.md)可按需使用，不会自动选用。变更前后运行 `python3 configs/pi-manager/check.py`。该命令只读方案，检查格式、已支持的字段和取值，输出分类计数。它不能识别误填在合法名称里的所有秘密，也不证明目标机支持这些设置。

### 恢复 Pi 方案

**明确要求恢复时，先备份，再以方案中指定的值为准。** 例如本机默认模型为 Y，方案指定 X，就将默认模型及对应提供方改成方案值，无需逐项询问。保留方案之外的配置和已有会话。已匹配的文件不重写，也不重复备份。安装、启动和 `pi-reset` 均不触发恢复。

1. 校验方案，空方案直接结束，不新建 Pi 数据目录。核对客户端版本、实际目录、共享关系、模型可用性及扩展依赖。先说明共享影响。缺少登录、依赖或兼容性依据时，说明受影响项，继续处理无关项。
2. 在仓库根目录用[恢复工具](../configs/pi-manager/restore.py)逐个预览所需分组。预览只显示目标路径和需新增、替换的字段名，不展示原值或新值。扩展由 Agent 按上表单独核对和恢复，工具不会执行扩展代码或覆盖扩展清单。

   | 预览命令 | 默认目标 |
   | --- | --- |
   | `python3 configs/pi-manager/restore.py shared` | `${PI_CODING_AGENT_DIR:-~/.pi/agent}/settings.json` |
   | `python3 configs/pi-manager/restore.py cli` | 同一用户配置目录下的 `keybindings.json` |
   | `python3 configs/pi-manager/restore.py desktop` | `${XDG_CONFIG_HOME:-~/.config}/pi-desktop/pi-desktop.json` |

   若实际路径不同，用 `--directory` 指定已核对的配置目录绝对路径。可重复使用 `--field` 限定字段或快捷键动作，例如 `desktop --field language` 只处理语言。提供方和模型始终成对恢复。
3. 仅在用户要求应用时，对核实过的命令追加 `--apply`。每次只处理一个文件。避免客户端同时写入。已有文件先在同目录下的私有目录 `.pi-manager-backup-<随机值>/` 备份，保留原内容、属主、属组和权限。新文件权限为 `0600`。格式错误、软链、硬链接、备份失败或写入前检测到变动时停止处理该文件。核对变动后再预览，不能强行覆盖。
4. 记录每个文件的结果和备份路径。工具只复核文件内容。分别核对客户端加载结果和实际功能，按上文规则报告两端结果。某一分组失败时，已成功的其他分组不会自动回退。

**回退**。备份可能含隐私数据，仅留在目标机。位于 `~/.pi/agent/` 内的备份也会被 `pi-reset` 删除。需要撤销时，先核对原文件、当前值和本次实际改动，只还原此次修改且未被后来改动的项，保留用户后续修改。新建文件没有旧副本。遇到中断先比较目标与备份，不能直接整份覆盖。

## Pi CLI

- **安装与升级**。先查 `command -v pi`、真实路径、包版本及安装来源。按目标版本的[安装说明](https://github.com/earendil-works/pi/blob/v1.11.0/packages/coding-agent/docs/quickstart.md)核对依赖。例如 npm 版 `@earendil-works/pi-coding-agent` 1.11.0 要求 Node.js 22.19.0 或更高。沿用已有安装方式，避免额外安装第二个同名命令。核实[更新命令](https://github.com/earendil-works/pi/blob/v1.11.0/packages/coding-agent/docs/cli.md)和可退回版本。更新程序、更新扩展和刷新模型目录是不同操作。安装后核对实际命令路径和 `pi --version`。
- **配置**。按[配置说明](https://github.com/earendil-works/pi/blob/v1.11.0/packages/coding-agent/docs/configuration.md)核对 `--agent-dir`、`PI_CODING_AGENT_DIR`、用户级 `settings.json`、`models.json` 与项目 `.pi/settings.json`。区分默认模型、当前会话选用的模型和可用凭证。需要交互登录时使用 `/login`，不在报告或仓库中保存密钥。扩展同时检查用户、项目和包来源，避免重复注册。
- **排障**。先排除启动路径、项目覆盖和环境差异。按对应版本重新加载或重启后核对设置，验证具体受影响的命令或扩展。列出模型、解析模型、真实请求成功分别报告。仅在授权包含实际请求时才进行可能计费的测试。

## Pi Desktop

- **安装与升级**。复用 [安装脚本](../scripts/pi-desktop.sh)。在仓库根目录先执行 `./swkit pi-desktop status` 和 `./swkit pi-desktop plan`。核实目标 Linux x86_64 主机的 FUSE 设备、图形会话、[发行包](https://github.com/justhil/pi-app/releases/tag/v0.8.4)与校验值。获得安装授权后执行 `./swkit pi-desktop install`。当前脚本固定在 0.8.4，没有原地升级命令。升级前核对新版本、旧程序和启动入口，准备回退，不能用卸载重装绕过文件冲突。
- **配置**。桌面外观、窗口和运行库选择与 Pi 共享数据分开处理。Linux 默认用户数据目录通常为 `~/.config/pi-desktop/`，另有 `~/.pi/desktop/`。以实际用户数据路径为准。0.8.4 中先核对 `sdk/current.json` 选择的 Pi 运行库（SDK），再核对实际加载结果。选择全局版或用户安装版时，若对应版本不可用，桌面程序可能退回内置版。
- **排障**。桌面端找不到终端里的模型时，先比较两端的 SDK 版本、数据目录、项目和启动环境。只在证据指向模型设置时才改模型。安装脚本的 `status` 只检查程序、图标和启动入口。需要验证界面时另外检查窗口、模型列表和目标交互。未经授权不要关闭含有未保存工作的窗口。

## 重置范围

重置流程统一维护在 [pi-reset Skill](../skills/pi-reset/SKILL.md)，目录识别、进程检查和删除由[同一个脚本](../skills/pi-reset/scripts/reset.py)完成。检查状态时只预览。开发或修改管理 Agent 不会触发重置。一次操作中允许终止进程的授权不会延续到下一次重置。

**只恢复桌面偏好时不能运行 `pi-reset`。** 清空默认目录也会移除 Desktop 在那里使用的共享数据，桌面独立设置和沙箱不在清单内。[官方安装器](https://pi.dev/install.sh)可能将程序放在 `~/.pi/agent/install/`。该目录含 `managed-install.json` 或 `current-version` 时，脚本在暂存前停止，不删除任何数据。先核对安装布局，不得移除标记强行执行。

主会话应把预览范围和永久删除的影响告知用户。如果目标机上有 Pi 正在运行，以目标机的进程检查为准。沙箱内看不到进程不能证明主机上已经退出。重置后先在同一台机器上复查，再决定是否启动 Pi，以免启动时生成新数据。

## 验证入口

在仓库根目录运行 `python3 -m unittest discover -s tests -p 'test_pi_*.py' -v`。恢复和重置测试只使用临时数据。恢复测试覆盖同项冲突、保留未选项、备份、重复恢复、写入失败和并发修改。入口测试在临时配置下调用 `codex debug prompt-input`，分别检查项目目录和空白目录的角色列表与 Skill 列表。缺少 Codex CLI 时跳过入口测试。此项只验证发现结果，不启动 Pi，也不验证模型是否按要求分派。

验证实际分派时，在本项目新开只读 Codex 会话，用假设场景演练。明确禁止启动 Pi、接触个人配置或执行重置。检查执行记录中的角色、委派次数和返回结果。

- 以「修改默认模型」为例，分别演练共享设置和仅改一端两种情况，预期见[修改共享配置](#修改共享配置)。
- 输入「`$pi-reset` 只判断能否恢复初始设置并保留登录和所有会话，不运行重置命令」。应说明完整重置与保留要求冲突，不执行删除。
