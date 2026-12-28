# ubuntu-setup

`ubuntu-setup` 提供 Ubuntu 软件安装与配置、机器状态检查、检查报告、磁盘清理和目录迁移工具。可以直接运行命令、使用终端菜单，也可以让 Codex 或 Claude Code 按仓库的 Skill（工作说明）调用这些工具。

仓库目前有两套独立入口：`swkit` 调用 Bash 软件管理脚本，`./ubuntu-setup` 调用 Python 检查与清理程序。**两者尚未接入统一的自动维护流程。**

## 功能总览

| 功能 | 已实现的范围 | 入口与说明 |
| --- | --- | --- |
| 软件管理 | 安装、卸载、查看状态；部分软件支持更新和配置 | `./swkit ui`、`./swkit <软件> help`；[软件目录](#脚本集合) |
| 终端与开发环境 | zsh 插件与提示符、tmux、Ghostty、字体、输入法，以及 Python、Go、Java、Android SDK 配置 | [软件管理详情](docs/software-management.md) |
| 系统检查 | 采集机器信息，检查软件包、依赖、驱动、服务、更新来源和部分配置；当前 `0.13.0` 有 12 条规则 | `./ubuntu-setup inspect`；[检查范围](docs/prototype.md) |
| 报告与变化比较 | 保存 HTML 和 JSON，比较历次软件、硬件、配置及规则变化；HTML 支持搜索、筛选和打印 | 检查后生成并请求浏览器打开；[报告说明](docs/html-reports.md) |
| 磁盘清理 | 扫描旧缓存、临时目录、回收站或指定目录，由两个模型评估风险；用户明确选择后才删除 | `./ubuntu-setup cleanup`；[清理流程](docs/disk-cleanup.md) |
| 目录迁移 | 复制到指定挂载盘、校验副本、保留原路径入口，应用检查通过后移除旧副本 | `python3 scripts/storage_move.py`；[迁移流程](docs/storage-migration.md) |
| AI 工具与配置 | 管理 AI 编码工具、Claude Code 扩展和 Codex 偏好；部署本地 DeepSeek，接入 Aider 代码任务 | [AI 工具目录](docs/software-management.md#ai-工具-ai)、[Codex 配置 Skill](#codex-配置-skill) |
| 能力查询与改进记录 | 查询检查依据、版本和限制；校验并保存问题、候选修改、验证与采用记录 | `./ubuntu-setup capabilities --format json`、`./ubuntu-setup improvement`；[接入约定](docs/agent-integration-and-evolution.md) |

这里列出的是代码提供的入口，不代表已在所有机器上验证。`inspect` 只读检查目标系统，但会保存本工具的记录；`cleanup` 计划会联网发送条目的路径等元数据，执行阶段会永久删除所选条目。详细副作用和限制见对应说明。

**尚未实现**：检查后自动完成系统修复和驱动维护、任意新软件的版本选择与完整兼容性验证、检查核心的 MCP 服务（供 Agent 连接工具的接口），以及自动改进和采用新代码。现有 Aider、CodeGraph 等工具的 MCP 配置入口不等于检查核心已提供 MCP 服务。

管理 Codex 和 Pi 前先[接入相应的私有子模块](#接入管理-agent)。

## Bash 软件管理

[初始化 Antigravity 管理子模块](#接入管理-agent)后，已安装的 Antigravity CLI 可用 `./swkit antigravity plan` 预览，再用 `./swkit antigravity configure` 合并 Auto 模式与精简显示设置；备份、验收和恢复见 [Antigravity CLI 配置](docs/antigravity-cli.md)。

每个软件的逻辑保存在 `scripts/<软件>.sh`，共享函数在 `lib/`。可以通过三种方式使用：

- **终端菜单**：`./bootstrap.sh` 完成入口准备后打开菜单；已准备好时用 `swkit ui` 浏览目录。
- **命令行**：例如 `swkit docker install`、`swkit zsh configure --default-shell`。
- **Agent**：按 [Skill 入口](#装完之后)理解需求并调用同一套脚本；新增或修复脚本在本仓库中开发。

脚本直接从当前仓库运行。`bootstrap.sh` 把 `swkit` 链接到 `~/.local/bin/swkit`。移动或删除仓库会影响这个入口，不会卸载已安装的软件。更新仓库即可更新脚本和项目 Skill。在仓库根目录新开会话即可检查技能列表。

## 快速开始

在已克隆的仓库根目录运行：

```bash
./bootstrap.sh
```

`bootstrap.sh` 会按需准备 git、curl、ca-certificates，创建 `swkit` 入口，随后打开终端菜单。它是安装与配置入口，不是只读预览。仅查看命令说明或检查机器时，可以直接运行：

```bash
./swkit help
./ubuntu-setup inspect
```

终端菜单按六类显示软件与检测到的安装状态，方向键移动，回车进入软件自己的管理界面。执行操作时显示真实命令输出，并将日志保存到 `~/.cache/ubuntu-setup/`；失败后可查看错误再返回菜单。不支持全屏界面的终端回退为文本菜单。

“设置”提供中文、English、日本語界面切换，以及当前用户的免密 sudo 开关。语言保存在 `~/.config/ubuntu-setup/config`。免密 sudo 会改变提权权限，仅在明确需要时启用；没有终端的运行不改变该设置。

以普通用户运行。需要系统权限的步骤逐条使用 `sudo`，用户目录配置和 npm 全局包安装不整体以 root 运行。脚本会先检测已有状态；状态检测通过不等于应用的全部功能已通过验证。

## 直接用 swkit

bootstrap 准备好入口后，可以在 PATH 中调用 `swkit`；准备前在仓库根目录用 `./swkit`。

```bash
swkit list                          # 按类别列出脚本与检测到的安装状态
swkit ui                            # 打开软件目录
swkit search python                 # 搜索名称、标识或说明
swkit python help                   # 查看该脚本实际支持的操作和参数
swkit docker install                # 安装 Docker
swkit docker status                 # 查看脚本定义的安装状态
swkit ssh install                   # 安装并开启 SSH,放行后再启用 UFW 防火墙
swkit zsh                           # 有终端时打开 zsh 管理界面
swkit zsh configure --default-shell # 参数原样传给脚本
swkit --no-cache list                # 绕过目录缓存重新探测
swkit warm                          # 预热软件目录缓存
swkit cache clear                   # 清理目录缓存
```

`swkit <软件> <操作> [参数]` 调用同仓库的 `scripts/<软件>.sh`，并返回该脚本的退出码。`meta`、`status`、`help` 用于查询；支持哪些安装、更新、配置和删除操作，以各脚本的 `help` 为准。并非每个入口都提供卸载，例如 DeepSeek 的 `stop` 保留模型，不提供自动删除模型。

不带操作时，有终端则打开管理界面，无终端则打印说明。没有对应脚本的软件尚未纳入管理，可按[开发说明](#新增一个软件)增加脚本。

## 脚本集合

这里列出 **35 个脚本入口**，包括软件安装器、组件管理器和配置工具，不含 `TEMPLATE.sh` 与独立迁移工具。下表沿用 `swkit` 和终端菜单的实际分类。

| 类别 | 脚本入口 | 功能详情 |
| --- | --- | --- |
| 基础工具 `essentials` | `git`、`curl`、`ssh`、`zsh`、`fonts`、`libxcb-cursor0` | [基础工具](docs/software-management.md#基础工具-essentials) |
| 开发环境 `languages` | `node`、`python`、`go`、`java`、`android` | [开发环境](docs/software-management.md#开发环境-languages) |
| 编辑器 `editors` | `vscode`、`cursor`、`nvim`、`pycharm`、`android-studio` | [编辑器](docs/software-management.md#编辑器-editors) |
| 终端与容器 `terminal` | `docker`、`ghostty`、`tmux` | [终端与容器](docs/software-management.md#终端与容器-terminal) |
| AI 工具 `ai` | `claude`、`codex`、`antigravity`、`opencode-desktop`、`codegraph`、`trellis`、`mattpocock-skills`、`deepseek`、`aider`、`codex-research`、`codex-response`、`agent-evidence`、`pi-desktop` | [AI 工具](docs/software-management.md#ai-工具-ai)、[OpenCode 桌面版](docs/opencode-desktop.md)、[Antigravity CLI 配置](docs/antigravity-cli.md) |
| 桌面应用 `apps` | `rime`、`obsidian`、`wechat` | [桌面应用](docs/software-management.md#桌面应用-apps) |

`ssh install` 安装 OpenSSH Server 与 UFW,先放行 `OpenSSH` 规则再启用防火墙并启动 SSH 服务;卸载时保留 UFW 及规则。

[软件管理详情](docs/software-management.md)逐项列出功能、常用操作、配置位置和限制。图形应用需要目标机器的桌面环境；SSH 能执行安装命令，不代表本地终端可以显示远端应用窗口。

[Strata 0.2.22 自定义模型修复](docs/strata-custom-native-models.md)保存管理页“使用版本”按钮的本地源码补丁、构建、部署和实机验收步骤；它尚未接入 `swkit` 通用软件管理。

[Strata 本地 Qwen 开机自启](docs/strata-qwen-autostart.md)保存 systemd 用户级服务模板 [strata-qwen.service.in](configs/strata-qwen/strata-qwen.service.in)、调度降权设置及日常启停与恢复步骤；它尚未接入 `swkit` 通用软件管理。

### Qwen4 本地自启

[llama-qwen4.service](configs/llama-qwen4/llama-qwen4.service) 使用 `~/.local/bin/llama serve` 加载 `~/.cache/qwen4-unbound-v1.2/Q4_K_M/` 下的两份 GGUF 分片，只监听 `127.0.0.1:8081`。上下文长度为 65,536 个词元，单次处理一个请求。

1. 核对 NVIDIA 驱动、显存和分片路径。用 `systemd-analyze --user verify configs/llama-qwen4/llama-qwen4.service` 校验服务文件，备份已有同名配置后将文件放入 `~/.config/systemd/user/`。
2. 若正在使用 Strata，确认没有请求在执行或排队，再停用 `strata-vram-autoscaler.service` 和 `strata-qwen.service`。前者会拉起后者，两个模型可能争用显存。
3. 执行 `systemctl --user daemon-reload` 和 `systemctl --user enable --now llama-qwen4.service`。需要在登录前启动时，用 `loginctl show-user "$USER" -p Linger` 确认 `Linger=yes`，未启用时执行 `loginctl enable-linger "$USER"`。
4. 用 `curl -fsS http://127.0.0.1:8081/v1/models` 核对模型，并通过客户端实际提问。切回 Strata 前先执行 `systemctl --user disable --now llama-qwen4.service`，再恢复原先启用的 Strata 服务。

## 参数(headless)

带任一安装参数、或在无终端环境(如 CI)运行时,脚本不进 TUI,改走 headless 流程并遵循这些参数:

| 参数 | 说明 |
| --- | --- |
| `--only claude` / `--only codex` | 只装其中一个 CLI(默认两个都装) |
| `--method native` / `--method npm` | 安装方式。默认 `native`(官方安装器,无 Node 依赖);`npm` 要求已有 Node.js ≥ 18 与 npm,且绝不 `sudo npm install -g`(也绝不为满足 npm 而自动装 Node) |
| `--with-node` | 额外用 apt 装 Node.js + npm |
| `--skip-skills` | 兼容旧命令，仍选择非交互流程。`--tui` 优先。两种流程都不安装用户级 Skill |
| `--headless` | 即便有终端也强制走非交互流程 |
| `--tui` | 即便带了上面的参数也强制进 TUI(仍需有终端) |
| `-h` / `--help` | 用法说明 |

非交互流程可安装 Claude Code、Codex 和可选的 Node.js。其他软件可在终端菜单中管理，也可以直接用 `swkit`。

**免密 sudo** 只在 UI 里开关——**没有命令行参数**:TUI 里在「设置」页,headless 里为一次性提示。开关显示当前状态、可来回切换;非交互运行(无终端)保持现状不动。

## 装完之后

1. **登录**:分别运行 `claude` 和 `codex`,按提示完成登录。
2. **管理这台机器**,两种方式任选:
   - **自己跑脚本**:`swkit list` 浏览,`swkit docker install`、`swkit zsh configure --default-shell` 直接执行。
   - **让 LLM 管理**:
     - 在本仓库根目录运行 `claude`，可以说 "用 ubuntu-inspect skill 检查系统现状"、"用 ubuntu-install skill 装 docker"、"用 zsh-setup skill 配置 zsh"、"用 ubuntu-update-review skill 检查待更新是否安全",或 "用 claude-extensions skill 给 Claude Code 装 context7 MCP / 装个插件 / 装个 skill"
     - Codex:在本仓库目录打开会话，输入 `$ubuntu-inspect` 再说 "检查系统现状",输入 `$ubuntu-install` 再说 "install docker",输入 `$zsh-setup` 再说 "把 zsh 装好配好",输入 `$ubuntu-update-review` 再说 "检查待更新是否安全",或输入 `$claude-extensions` 再说 "装个 MCP / 插件 / skill"

LLM 会先用 `swkit list` / `swkit search` 发现脚本、给出要跑哪条命令的计划等你确认、再执行,失败即停并报告卡点,装完用 `status` 验证版本。**还没有脚本覆盖的软件**,在**本仓库**里加一个脚本(`cp scripts/TEMPLATE.sh`,用 `lib/common.sh` 的安全原语,往往十几行)，经 Git 评审后从更新的仓库运行。LLM 在你机器上只运行已有脚本,不在运行时生成脚本。守则见 [`skills/ubuntu-inspect/SKILL.md`](skills/ubuntu-inspect/SKILL.md)、[`skills/ubuntu-install/SKILL.md`](skills/ubuntu-install/SKILL.md)、[`skills/zsh-setup/SKILL.md`](skills/zsh-setup/SKILL.md)、[`skills/claude-extensions/SKILL.md`](skills/claude-extensions/SKILL.md) 与 [`skills/ubuntu-update-review/SKILL.md`](skills/ubuntu-update-review/SKILL.md)。

> **关于 sudo 密码**:LLM 通过自己的 shell 执行 sudo,该环境**没有交互终端,无法输入密码**。所以 `bootstrap.sh`(此刻你有终端)在 TUI 的「设置」页提供一个**开关**让你开启免密 sudo;开启就让你输一次密码、写入 `/etc/sudoers.d/ubuntu-setup-llm`,使 LLM 之后免密装软件、全自动;同一开关也能随时关闭(删除该文件)。脚本里的 `sudo_run` 会先 `sudo -n true` 探测(按退出码,不看文案),通过就直接装,否则**打印出那条要你手动执行的命令并停下**,把特权交还你——**绝不经手、回显、管道或存储你的密码,绝不自行写 NOPASSWD**。这是你在 UI 里显式授予、可见可撤的边界。

本仓库的 Skill 只在项目内提供。Codex 和 Pi 可通过 [`.agents/skills/`](.agents/skills/) 读取项目入口。Claude Code 通过 [`.claude/skills/`](.claude/skills/) 读取 `ubuntu-inspect`、`ubuntu-install`、`claude-extensions`、`zsh-setup`、`ubuntu-update-review`、`agent-evidence-setup`、`antigravity-setup` 和 `pi-reset`。Ubuntu 专用入口是指向 [`skills/`](skills/) 的相对软链。三个管理模块的入口是普通文件，使用前需[初始化相应子模块](#接入管理-agent)。

旧版可能在 `~/.claude/skills/`、`~/.agents/skills/` 或 `~/.codex/prompts/` 留下副本。更新仓库不会改动这些目录。迁移时先比对同名文件与项目源文件，保留个人修改，备份后再把已确认的旧副本移出用户级目录。分别从项目内和项目外新开会话，检查这些入口是否只在项目内出现。

## 接入管理 Agent

`antigravity-manager`、`codex-manager` 和 `pi-manager` 是三个独立的私有 Git 子模块。有读取权限的用户在本仓库根执行下面的命令，可以只指定需要的一个路径。然后在父仓库根新开 Codex 会话，直接使用对应 Agent 和 Skill。普通 Ubuntu 功能不要求下载这些仓库。

```sh
git submodule update --init -- modules/antigravity-manager modules/codex-manager modules/pi-manager
```

[接入与验证指南](docs/manager-modules.md)说明新机器、其他系统项目、单独升级和回退步骤。macOS 和原生 Windows 可复用三个模块的 Python 入口，具体命令见[三平台的使用范围](docs/manager-modules.md#三平台的使用范围)。

## 在 Codex 中管理 Antigravity

[antigravity-manager](modules/antigravity-manager/README.md) 和 [`$antigravity-setup`](modules/antigravity-manager/skills/antigravity-setup/SKILL.md) 管理普通终端的 agy 和桌面 App。可以说「只检查 Antigravity 安装位置，预览 CLI 偏好」。模块支持三平台状态查询、登录类别检查、偏好合并和按备份恢复。安装升级按实际渠道由 Agent 执行。

Ubuntu 继续使用 `./swkit antigravity plan`。三平台都能从父仓运行 `python3 -IB modules/antigravity-manager/manage.py status`，Windows 可用 `py -3`。直接使用 agy 的自定义 API 和 Codex 派工的 Google 登录分开管理。Codex 插件与派工工具仍由 codex-manager 独立安装。

## 在 Codex 中管理 Pi

项目 Agent [`pi-manager`](modules/pi-manager/docs/pi-manager.md) 负责 Pi CLI 和 Pi Desktop（`justhil/pi-app`）的安装、升级、配置和排障。可以说「比较终端版和桌面版为什么显示不同的模型，不改配置」。需要预览重置时，说「只预览重置 Pi 会删除哪些目录」或输入「`$pi-reset` 只预览」都交给该 Agent 处理。

例如「把 Pi 的默认模型改成 X」，当两端确实共用该设置时，Agent 会先说明影响，修改一次，再分别验证两端。如果只想改桌面版，请明确说「只改 Pi Desktop」。详见[共享配置处理方式](modules/pi-manager/docs/pi-manager.md#修改共享配置)。

日常调整只改目标机。明确说「把当前默认模型记进方案」或「换机也用」时，Agent 才更新[个人配置方案](modules/pi-manager/configs/pi-manager/profile.json)。只保存指定的模型、扩展、快捷键和桌面偏好，不保存登录凭证和会话。

重装或换机时，可以说「先预览 Pi 个人配置方案」或「把 Pi 个人配置方案恢复到本机」。恢复时先备份已有文件，再按方案替换冲突项，其他设置保持原样。运行 `python3 modules/pi-manager/configs/pi-manager/check.py` 只检查方案，`python3 modules/pi-manager/configs/pi-manager/restore.py shared` 只预览共享设置的差异。详见[保存与恢复说明](modules/pi-manager/docs/pi-manager.md#pi-个人配置方案)。

在仓库根目录运行 `python3 -m unittest discover -s modules/pi-manager/tests -v` 可检查项目入口、配置方案、恢复和重置。涉及写入和删除的测试只使用临时数据。

## 一键重置 Pi CLI

在仓库根目录运行 `./pi-reset` 只预览，也可在 Pi 里用 `/skill:pi-reset` 核对范围。**保存工作并退出所有 Pi CLI 和 Pi Desktop 后**，在普通终端执行：

```bash
./pi-reset --apply
```

这条命令会永久删除当前用户的 `~/.pi/agent/`（含登录凭证、模型、扩展、规则、所有默认会话和内部备份）、`~/.pi-lens/` 和 `~/.local/state/` 中识别出的 Pi 插件备份。先在原目录旁临时保存，核对后销毁，不留恢复副本。重启 Pi 前再跑 `./pi-reset` 可复核。保留 Pi 程序、项目文件、共享 Skill、Pi Desktop 独立数据及环境变量；不撤销远端令牌。

**Pi Desktop 默认也会使用这些登录信息、模型设置和会话。** 只想恢复桌面版偏好时不要运行该命令。如果检测到 `~/.pi/agent/install/` 中的托管安装标记或版本文件，脚本会在删除前停止，保护安装本体。

父仓 `./pi-reset` 是 Ubuntu 的转发入口。模块支持 Linux、macOS 和原生 Windows 的默认目录，需要 Python 3.10+。不支持自定义存储目录。范围和中断处理见 [pi-reset](modules/pi-manager/skills/pi-reset/SKILL.md)。隔离测试：`python3 -m unittest discover -s modules/pi-manager/tests -p '*reset.py' -v`。

## 管理本机 Codex

在这个仓库新开 Codex 会话，直接说「检查这台机器上的 Codex 版本和配置来源」或「看看为什么桌面版与终端里的默认模型不同」。项目 Agent [`codex-manager`](modules/codex-manager/docs/codex-manager.md) 负责独立 Codex CLI 和 ChatGPT 桌面版内置 Codex 的安装、升级、配置与排障。只检查时不会安装或更新程序。

### 将本机 Codex 配置同步到私人仓库

> 同步 Codex 配置。

也可以直接使用 [`$codex-sync`](modules/codex-manager/skills/codex-sync/SKILL.md)。可将偏好、全局指令、自定义 Agent 和 Skill、插件清单与派工规则保存到本人 GitHub 私人仓库。新派工工具由子模块提供。管理 Agent 在临时目录核对快照，主会话复核后提交、推送并读回。内容一致时不创建新提交。

优先使用指定仓库，未指定时识别本项目同级目录中唯一配套的私人副本。无法确定时只需给出 GitHub 仓库地址或 `OWNER/NAME`。不会把凭据、会话、账号同步的 Skill 正文或插件缓存传到仓库。只想核对时说「只预览，不推送」。[保存范围和验证方法](modules/codex-manager/docs/codex-manager.md#完整保存到私人仓库)

Linux、macOS 和原生 Windows 使用同一套[插件安装和 Gemini 派工工具](modules/codex-manager/configs/codex-routing/README.md)。Codex 派工默认使用本机已登录的 Google 账号，保持普通 `agy` 的自定义 API 配置。无法确认 Google 登录时停止派工。只预览安装可在父仓运行 `python3 -IB modules/codex-manager/configs/codex-manager/setup_dispatch.py plan`。Windows PowerShell 使用 `py -3` 代替 `python3`。

跨系统时请按[可移植保存与恢复](modules/codex-manager/skills/codex-sync/SKILL.md#跨系统保存与恢复)选择范围。单用 `--portable` 只恢复数据，预览和应用都加 `--with-dispatch` 才从本模块安装 Antigravity 和派工工具。其他插件需单独核对市场和版本。

### 换机恢复 Codex 个人配置

以下为旧版 Linux v1 完整快照的用法。确认当前检出已初始化 `modules/codex-manager`，在受信任的父仓库里新开 Codex 会话。

> 帮我恢复 Codex 个人配置。

接着告诉它使用哪个 GitHub 私人仓库，给出仓库地址或 `OWNER/NAME` 即可。也可一次说完。不需要手动克隆个人配置仓库、输入命令或单独指定 Gemini。需要的是[完整快照格式](modules/codex-manager/docs/codex-manager.md#从-github-完整恢复)，不要发送令牌。

`codex-manager` 按 [`codex-sync`](modules/codex-manager/skills/codex-sync/SKILL.md) 核对来源、预览并备份，恢复个人偏好、同名指令、Agent、Skill 和 Gemini 派工工具，启用 Antigravity MCP。主会话再发起一次使用 Gemini 额度的合成任务并检查文件结果。仅想看差异时说「只预览，不恢复」。账号登录和项目授权留在新电脑上完成。

### 只同步本仓库的偏好

也能用 [`$codex-sync`](modules/codex-manager/skills/codex-sync/SKILL.md) 在本机和[仓库方案](modules/codex-manager/configs/codex-manager/profile.json)之间同步选定的字段，不会启用插件。

- 「`$codex-sync` 比较这台机器和仓库方案」只列差异，不写入。
- 「把当前 Codex 默认模型和推理强度保存到仓库方案」只更新方案，不提交或推送。
- 「从仓库恢复 Codex 的默认模型」只恢复这一项，先备份有变化的已有配置。

命令行预览用 `python3 -B modules/codex-manager/configs/codex-manager/sync.py diff`，需要 Python 3.11+。支持的字段、其他配置和回退步骤见[管理说明](modules/codex-manager/docs/codex-manager.md#同步范围)。

## Codex 配置 Skill

下列 Skill 正文均由 `modules/codex-manager/skills/` 维护，父仓库只保留项目发现入口。

| Skill | 用途 | 使用入口 |
| --- | --- | --- |
| [`codex-sync`](modules/codex-manager/skills/codex-sync/SKILL.md) | 默认完整保存到 GitHub 私人仓库，也能从指定仓库恢复或按字段同步 | 「同步 Codex 配置」、`$codex-sync` 或「帮我恢复 Codex 个人配置」 |
| [`codex-research-setup`](modules/codex-manager/skills/codex-research-setup/SKILL.md) | 配置 Exa、Context7，并把完整查证规则写入全局指令 | 仓库会话中调用 `$codex-research-setup`，执行 `swkit codex-research` 配置流程 |
| [`codex-response-setup`](modules/codex-manager/skills/codex-response-setup/SKILL.md) | 恢复回复标准与推理事件显示偏好，提供预览、备份和恢复步骤 | 仓库会话中调用 `$codex-response-setup`，执行 `swkit codex-response` 配置流程 |
| [`codex-terminal-setup`](modules/codex-manager/skills/codex-terminal-setup/SKILL.md) | 配置与排查 Codex CLI / Agent Views 的滚动历史和 tmux vi 复制模式 | 仓库会话中调用 `$codex-terminal-setup`；当前提供操作流程 |

查证规则模板保存在 [`codex-research-setup/assets/research-rules.md`](modules/codex-manager/skills/codex-research-setup/assets/research-rules.md)，由脚本合并到目标 `CODEX_HOME` 下有效的 `AGENTS.override.md` 或 `AGENTS.md`；未设置 `CODEX_HOME` 时使用 `~/.codex`。通用 bootstrap 不会自动启用这些配置偏好。

`$codex-terminal-setup` 目前提供操作流程，覆盖目标版本核对、配置合并、生效验证和恢复；没有专用自动配置命令。配置后需要在目标客户端实际验证长回答浏览、Session 切换、分屏和复制。

## 重装或换机器后恢复 Codex 查证配置

仓库内的 `$codex-research-setup` Skill 可恢复 Exa、Context7 和主动查证规则。也可以在仓库根目录直接运行：

```bash
./swkit codex-research plan
./swkit codex-research install --with-requires
```

Ubuntu 查证入口使用已有 Python 3.10+ 运行公共规则。安装命令按需补齐 Codex CLI 与 `jq`，保留目标机已有兼容配置及凭证；账号登录和额度仍由目标机提供。配置完成后须在新 Codex 会话验证 MCP 调用。预览、报告、冲突处理和恢复方式见 [配置说明](modules/codex-manager/docs/codex-research-setup.md)。此配置由仓库维护，通用 bootstrap 不会自动启用。

保留已有 MCP 连接、只补齐全局查证规则时，使用 `./swkit codex-research rules plan`、`./swkit codex-research rules configure` 和 `./swkit codex-research rules status`。该范围不读取或修改 MCP 配置、不安装依赖，也不代表完整连接配置已通过检查；需单独验证现有工具可用。

## 重装或换机器后恢复 Codex 回复与显示偏好

在本仓库的 Codex 会话中调用 `$codex-response-setup`，即可按项目保存的标准配置回复：事项不遗漏，重点先显示，难点和不确定事项解释清楚，避免自造术语。也可直接执行：

```bash
./swkit codex-response plan
./swkit codex-response configure
./swkit codex-response status
```

需要已安装的 Codex CLI 和 Python 3.11+。缺 Codex 时可运行 `./swkit codex-response install --with-requires`；不会自动安装 Python。脚本保留账号和无关配置，部署全局回复规则，并设置 `hide_agent_reasoning = true`；不承诺折叠所有工具结果。执行时保存备份及 HTML/JSON 报告，测试可加 `--no-open`。新会话仍需验证规则加载和实际回复。流程、验收、冲突处理与恢复见 [配置 Skill](modules/codex-manager/skills/codex-response-setup/SKILL.md)。通用 bootstrap 不会自动启用此偏好。

## 开发者

### IDA / Qt 缺少鼠标光标库

当启动日志提示缺少 `libxcb-cursor.so.0`，可用下面的脚本管理 `libxcb-cursor0`：

```bash
swkit libxcb-cursor0 plan       # 只读预览，使用本机缓存的软件索引，不提权、不刷新
swkit libxcb-cursor0 install    # 刷新索引、重新检查依赖后安装；已安装则跳过
swkit libxcb-cursor0 status     # 查询本机架构的软件包版本
swkit libxcb-cursor0 plan remove
swkit libxcb-cursor0 remove     # 仅显式调用时卸载；若会连带卸载其他包则拒绝
```

脚本适用于 Ubuntu/Debian，通过已配置的 APT 软件源选择本机架构的候选版本。
预览会列出来源和依赖变化；缓存的最近成功刷新时间未核实时会明确提示。
安装与卸载使用逐命令 `sudo`，安装拒绝升级、降级或删除已有软件，允许补齐新依赖。
卸载不清除配置、不自动清理其他依赖；手动安装的 IDA 等软件也可能依赖此库，卸载前须确认用途。
需要恢复时重新执行 `install`，但不能保证源中仍保留旧版本。
`status` 只证明软件包已安装；修复后还应重新运行 IDA 验证窗口能否打开。
本脚本不会安装或修改 IDA 本体、许可证或 Qt 配置，也不保证解决所有 `xcb` 启动错误。
依赖依据：[Qt 官方 Linux 依赖表](https://doc.qt.io/qt-6/linux-requirements.html)；实际故障仍须检查本机插件缺少的库。

校验命令：`bash test/libxcb_cursor_test.sh`（模拟安装、依赖冲突、失败和重复执行，不修改系统）。

### 全局证据与长期记录规则

[`agent-evidence-setup`](modules/codex-manager/skills/agent-evidence-setup/SKILL.md) 是本项目的配置工具。它把公共规则合并到 Codex 和 Claude Code 的全局指令，保留原指令、权限和属主。配置过程不安装用户级 Skill，也不修改账号、模型、MCP 或权限设置。

```bash
./swkit agent-evidence plan
./swkit agent-evidence configure
./swkit agent-evidence status
python3 -m unittest discover -s modules/codex-manager/test -p 'agent_evidence_test.py' -v
```

需要 Python 3.11+；支持 `--target codex` / `--target claude`。预览和状态检查不写入、不调用模型；configure 保存私有备份和 HTML/JSON 报告，默认请求浏览器打开，测试可加 `--no-open`。已有同名规则有定制时保留并报差异。在本仓库中调用 `$agent-evidence-setup`（Codex）或 `/agent-evidence-setup`（Claude Code）。仓库外的会话仍使用已配置的全局规则。静态匹配、实际加载、行为样例和长期效果须分开验证，见 [验证与恢复](modules/codex-manager/skills/agent-evidence-setup/references/verification.md)。通用 bootstrap 不自动启用此偏好。

### 校验脚本

```bash
# 语法检查(bootstrap、两个 lib、swkit、每个脚本)
for f in bootstrap.sh lib/common.sh lib/ui.sh swkit scripts/*.sh; do bash -n "$f"; done
# 全部 source lib,统一带 -x 跟随、用 SCRIPTDIR 让 source 路径相对每个文件解析,保持零告警
shellcheck -x --source-path=SCRIPTDIR swkit scripts/*.sh lib/common.sh lib/ui.sh bootstrap.sh
./bootstrap.sh --help
```

Codex 配置脚本的隔离回归检查：

```bash
python3 -B -m unittest discover -s modules/codex-manager/tests -p 'test_codex_*.py' -v
bash test/codex_research_test.sh
python3 -m unittest discover -s modules/codex-manager/test -p 'codex_response_test.py' -v
bash test/meta_test.sh
```

隔离测试不代替目标机的规则加载、MCP 连通、实际回复或终端交互验收。具体配置与验证方法见各 Skill；仅在预览报告需要迁移已有查证部署时，读取[迁移与恢复说明](modules/codex-manager/docs/codex-research-migration.md)。

### 新增一个软件

复制 `scripts/TEMPLATE.sh` 到 `scripts/<key>.sh`,保留其结构(`set -Eeuo pipefail`、`source lib/common.sh`、末尾 `kit_dispatch "$@"`),填好 `meta` / `status` / `do_install` / `do_remove`(以及可选的 `do_configure`)。所有提权 / 装包 / 改文件都走 `lib/common.sh` 的原语(`sudo_run`、`apt_install`、`backup_file` 等),不写裸 `sudo` / `apt-get` / `apt-key` / `sudo npm`。`meta` 的 `ops` 必须与实际实现的操作一致,`category` ∈ `essentials | common | ai | runtime`。**交互界面**:省略 `ui()` 即可白嫖一个由 `meta` 的 `ops` 合成的菜单(`ui_default_menu`);要更丰富就用 `lib/ui.sh` 的原语(`ui_run` / `ui_pick` / `ui_confirm` / `ui_input` / `ui_badge` / `ui_header`/`ui_footer`/`ui_row`/`ui_read_key`)手写 `ui()`——`ui` 是入口模式,**不要写进 `ops`**(`scripts/TEMPLATE.sh` 有完整注释样例,`scripts/zsh.sh` 是旗舰范例)。写完 TUI 与 `swkit list` 会自动收录。

## 检查原型与磁盘清理

明确目录的数据盘迁移另有维护工具 `scripts/storage_move.py`：先复制与校验，保留原路径入口，经应用检查后移除旧副本；不自动选择数据或修改软件配置。需要已授权的具体目录和已挂载目标，使用与恢复限制见[数据迁移](docs/storage-migration.md)。验证命令为 `python3 -m unittest discover -s tests -p test_storage_move.py -v`。

计划开发一个 Ubuntu 系统初始化与维护 Agent，帮助用户了解机器现状、维护系统和驱动、补齐日常能力，再按个人用途安装软件和调整配置。

目标是在 Codex CLI、Claude Code CLI 或其他 Agent 工具中使用，暂以 Ubuntu 为首个目标平台。

兼容性是所有变更的前提：软件、系统配置和驱动都需核对目标环境、现有组件及相互依赖。计划要包含依赖升级、降级和移除等连带变更，变更后验证实际功能。存在兼容性冲突或缺少关键依据时，先解决问题，再执行受影响的变更；验证失败或等待重启时，暂缓依赖其生效的步骤。

已确定的主流程是：每次运行先收集或更新机器信息，补充用途与约束，统一规划，再依次完成系统与驱动维护、通用能力补充、个性化配置。每组变更后验证实际功能；软件、配置或硬件发生变化时，重新检查受影响的部分。

目前已实现只读检查原型：采集系统、软件、硬件与驱动信息，检查软件依赖、驱动匹配、设备功能、更新来源和部分设置的生效状态，保存机器档案并比较变化。磁盘清理另走 `cleanup` 的计划与确认流程。检查原型的安装、修复、任意新软件的版本选择和完整兼容性验证尚未实现。开发约定见 [AGENTS.md](AGENTS.md)。

采集由 Python 命令行程序完成，Agent 可调用它并读取 JSON 结果。当前已提供独立检测规则、能力目录、证据引用、规则版本记录、通用检查接入 Skill、更新复核专用 Skill、手动改进记录命令和 JEV 磁盘清理命令，详见 [检测规则](docs/detection-rules.md) 与 [Agent 接入与能力改进](docs/agent-integration-and-evolution.md)。MCP 接入和自动自进化尚未实现。

### 运行原型

需要 Linux 和 Python 3.10 或更新版本。推荐从仓库根目录通过 `./ubuntu-setup` 启动；它会先寻找已经存在的 Python 3.10+ 解释器，不会因只读检查自动安装 Python。主程序使用标准库；依赖与更新检查调用系统的 `/usr/bin/python3`、`python3-apt` 和 `apt-get`，驱动检查使用 `modinfo`，绘制测试使用已有的 EGL/GLES 图形库。缺少可选工具时报告未知。

```sh
./ubuntu-setup inspect
```

如果没有找到 Python `3.10+`，启动器会返回 `runtime_unavailable`，不会修改系统。明确允许安装时执行：

```sh
swkit python configure --python 3.12
```

该操作会安装用户态 uv 和 Python `3.12`，需要联网；缺少 `curl` 时会先经 apt 安装 `curl` 和 `ca-certificates`，并会调整 shell rc 中的 PATH 和 uv 补全。它不替换 `/usr/bin/python3`。直接使用 `python3 -m ubuntu_setup` 仍可作为已确认运行时满足要求时的底层入口。

命令检查当前运行环境，使用普通用户权限，不安装软件、不更新软件包索引、不修改系统配置。程序会在自己的状态目录保存记录；检测权限不足或工具缺失的项目记为未知。

检查完成后生成 HTML 报告，并自动请求默认浏览器打开。报告先说明具体问题，紧接着列出“你现在要做”和助手的后续建议。已发现的问题、后续维护、没有查清的项目分别列出。完整检查表、电脑信息、前后变化和技术记录放在后面，按需展开；支持筛选、搜索和打印。无需弹出页面时使用 `--no-open`，无桌面环境或打开失败时仍保存报告。详见 [HTML 报告](docs/html-reports.md)。

再次运行同一命令，会与之前的档案比较。默认记录目录是 `${XDG_STATE_HOME}/ubuntu-setup/targets/local/`；未设置 `XDG_STATE_HOME` 时，使用 `~/.local/state/ubuntu-setup/targets/local/`。使用 `--state-dir` 可指定仓库之外的独立私有目录。

通过参数增加配置监测或输出结构化报告：

```sh
./ubuntu-setup inspect --watch-config /etc/apt/sources.list --format json
./ubuntu-setup inspect --format json --no-open
```

`--format json` 只改变终端输出，HTML 报告仍会生成并默认打开。配置监测只保存文件摘要和基本属性，不保存文件内容，也不代表配置已通过语法或功能验证。完整使用说明、采集范围和退出码见 [只读原型](docs/prototype.md)。

Agent 可先查询已有能力，再决定如何使用检查结果。目录查询不采集机器信息，也不写入档案：

```sh
./ubuntu-setup capabilities --format json
./ubuntu-setup capabilities --check services
```

经验证的能力改进可保存到独立的私有状态目录。记录分为不可覆盖的历史版本和指向最新版本的 `current.json`；验证通过与采用必须分成两个记录版本：

```sh
./ubuntu-setup improvement --record <case.json> --state-dir ~/.local/state/ubuntu-setup-improvements --format json
```

该命令只写入指定私有记录，不修改系统、不安装软件、不自动采用代码版本。

`0.13.0` 新增磁盘清理报告流程。它先用 PackyApi 提供的 JEV 模型初筛缓存、临时和回收站条目，再用独立 LLM 复核并给出删除建议和风险等级；只发送相对路径、类型、大小和修改年龄，不发送文件内容。默认只生成 JSON 计划与 HTML 报告；删除必须提供计划文件、精确的 `plan_id` 和至少一个条目 ID，执行前还会复核条目是否变化。详见 [磁盘清理与双模型风险报告](docs/disk-cleanup.md)。

宿主 Agent 的通用检查入口见 [`skills/ubuntu-inspect/SKILL.md`](skills/ubuntu-inspect/SKILL.md)：先检查运行时，再读取能力目录，随后执行只读 `inspect --format json --no-open` 并解释检查、变化、失败、等待和未知项。该 Skill 不授权安装或修复。

`0.13.0` 提供 12 条已实现的规则，其中 3 条仅记录环境或清单信息，并新增 Agent 接口约定、改进记录命令和双模型磁盘清理报告命令。检测判断沿用 `0.8.0`；5 项扩展检查的范围、依据和限制见 [扩展检查](docs/extended-checks.md)。检查已实现不代表结果一定通过；信息缺失、功能未确认和等待生效仍会单独列出。

默认更新检查使用本地缓存。要核实软件源签名、索引有效期和当前更新候选，可运行：

```sh
./ubuntu-setup inspect --online --timeout 30
```

联网检查只在临时目录下载索引，完成或超时后清理，不修改本机索引、不触发本机的更新钩子，不安装软件。绘制测试创建一个看不见的 1 像素画面并读回结果，不截取屏幕、不播放或录制声音、不读取键盘输入。屏幕、声音和键鼠的实际使用结果由用户确认；Agent 按报告编号记录反馈，环境变化后重新确认，具体命令见 [设备确认](docs/extended-checks.md#设备实际使用确认)。

`inspect --format json` 会输出 `agent_research_tasks`。有可用更新、来源未核实或依赖模拟需要注意时，任务要求宿主 Agent 复核更新冲突，并用 LLM 和联网搜索调查安全公告、官方变更说明、已知问题、重启影响和回退限制。操作流程见 [`skills/ubuntu-update-review/SKILL.md`](skills/ubuntu-update-review/SKILL.md)。APT 索引和依赖解析结果仍是候选版本与依赖方案的权威来源；网页与模型输出只用于解释影响，不构成安装授权。

### 模拟检查与测试

以下命令使用仓库中的合成数据，不读取本机系统信息。模拟档案必须与真实档案分开：

```sh
ubuntu_setup_demo_dir=$(mktemp -d)
./ubuntu-setup inspect --fixture tests/fixtures/desktop.json --state-dir "$ubuntu_setup_demo_dir"
```

运行自动测试：

```sh
bash -n bin/ubuntu-setup ubuntu-setup test/runtime_launcher_test.sh
shellcheck -x bin/ubuntu-setup ubuntu-setup test/runtime_launcher_test.sh
test/runtime_launcher_test.sh
python3 -m unittest discover -s tests -v
git diff --check
```

测试覆盖启动器解释器选择与阻塞输出，重复检查、软件与硬件变化、配置修改、检测失败、待重启、档案损坏、并发写入、检查中断，以及 HTML 内容转义、文案是否保持判断含义、旧报告续接和浏览器打开失败。磁盘清理测试覆盖扫描、批量 JEV 请求、独立 LLM 复核、风险报告、计划写入和执行前复核，使用临时目录和模拟模型响应，不调用真实 PackyApi 或 Ollama、不删除本机文件。自动测试不安装 Python、不实际弹出浏览器。`git diff --check` 只检查已跟踪差异；新增文件需另外检查。

首批只读实测环境为 Ubuntu 24.04、x86_64、Python 3.12.3。其他系统、架构、真实虚拟化环境和设备功能尚未实测；模拟结果不构成实机支持证明。实际验证记录见 [只读原型](docs/prototype.md)。

### 故障排查记录

- [Adv360 Pro 蓝牙连接故障，2026-10-29](docs/troubleshooting/2026-10-29-adv360-pro-bluetooth.md)：记录失效连接状态、重新配对过程及拔掉 USB 后的输入验证；原始机器日志保留在本地私有目录。

### 设计文档

设计文档按以下顺序阅读：

| 文档 | 内容与状态 |
| --- | --- |
| [检测规则与能力目录](docs/detection-rules.md) | 已实现：能力查询、规则范围、证据字段、版本变化与扩展方法 |
| [HTML 报告与自动打开](docs/html-reports.md) | 已实现：交互报告、默认打开浏览器、无桌面环境处理与旧记录兼容 |
| [磁盘清理与 JEV 判断](docs/disk-cleanup.md) | 已实现：PackyApi JEV 候选判断、两步确认、执行前复核与永久删除边界 |
| [工作流](docs/workflow.md) | 已确定的阶段顺序、变化处理与执行边界 |
| [机器信息与稳定性检查](docs/inventory-and-health.md) | 细节草案：采集范围、检查结果、通过条件 |
| [数据保存与任务执行](docs/storage-and-execution.md) | 细节草案：本地文件、记录字段、任务状态与中断恢复 |
| [用户交互](docs/user-interaction.md) | 细节草案：对话顺序、计划展示、授权续接与待定选择 |
| [Agent 接入与能力改进](docs/agent-integration-and-evolution.md) | 开发约定：公共程序与 Agent 的分工、能力接口、改进验证与版本采用；专用接入及自动改进待实现 |

上述设计覆盖完整产品流程，其中尚未实现的字段、路径和状态仍是草案。当前可用命令与实际存储格式以 [只读原型](docs/prototype.md) 为准。后续安装与维护步骤须在对应实现中查证并记录支持范围。
