# 软件管理功能目录

这里整理当前 `scripts/*.sh` 提供的功能，分类与 `swkit`、终端菜单一致。返回 [README](../README.md#功能总览)。

**目录说明代码能做什么，不代表软件已安装，也不代表当前机器已通过功能验证。** 安装渠道和可用版本由脚本结合目标环境选择；实际安装前仍须核对对应版本的来源、依赖和兼容性。

## 使用方式

bootstrap 创建命令入口后使用 `swkit`；尚未创建入口时，在仓库根目录使用 `./swkit`。

```bash
swkit list                 # 按类别查看脚本和安装状态
swkit search python        # 搜索功能
swkit python help          # 查看完整操作、参数和限制
swkit python status        # 读取该脚本定义的安装状态
swkit python               # 有终端时打开组件管理界面
```

下表中的操作写在脚本名后，例如 `docker` 的 `configure` 对应 `swkit docker configure`。带参数的操作以各脚本 `help` 为准；`meta` 中的 `ops` 列出主要操作，额外的组件操作也可能在 `help` 中提供。

## 基础工具 essentials

| 脚本 | 能做什么 | 主要操作与限制 |
| --- | --- | --- |
| [`git`](../scripts/git.sh) | 安装 Git，设置全局提交用户名和邮箱 | `install`、`remove`、`configure`；配置写入当前用户的 `~/.gitconfig` |
| [`curl`](../scripts/curl.sh) | 安装命令行下载工具和 TLS 证书包 | `install`、`remove` |
| [`zsh`](../scripts/zsh.sh) | 安装 zsh，管理 Oh My Zsh 框架、提示符、插件和默认 Shell | `install`、`remove`、`configure`、`default-shell`；组件可以单独管理，详见下文 |
| [`fonts`](../scripts/fonts.sh) | 安装 Nerd Fonts，即包含终端图标字形的字体；应用到支持的本地终端或桌面 | `install`、`remove`、`apply`、`configure`；只写用户目录，SSH 客户端仍需安装和选择字体 |
| [`libxcb-cursor0`](../scripts/libxcb-cursor0.sh) | 安装 Qt 图形应用可能缺少的 xcb 鼠标光标依赖 | `plan`、`install`、`remove`；有只读依赖预览，案例见 [IDA 排查](../README.md#ida--qt-缺少鼠标光标库) |

### zsh 与字体配置

zsh 的框架、提示符和插件分别管理：

- 框架：`install-omz`、`uninstall-omz`。
- 提示符：`prompt git|plain|starship|powerlevel10k|pure`。
- 独立插件：`add-plugin <名|git-url>`、`remove-plugin <名>`；内置清单包括 autosuggestions、syntax-highlighting、completions、history-substring-search、fzf、zoxide。
- Oh My Zsh 原生插件：`add-omz-plugin <名>`、`remove-omz-plugin <名>`；另有 `omz-setting <key> <值>` 管理更新、纠错等选项。
- 批量配置：`configure` 支持框架、提示符、插件、别名和默认 Shell 等参数，无参数时使用保守基线。

偏好写入 `~/.config/zsh/ubuntu-setup.conf`，生成 `~/.config/zsh/ubuntu-setup.zsh`，由 `~/.zshrc` 引用，保留用户自己的配置。选择 Starship 或 Powerlevel10k 时会调用字体脚本安装 MesloLGS NF。

字体脚本提供 MesloLGS、JetBrains Mono、FiraCode、Hack，安装到 `~/.local/share/fonts`，偏好保存在 `~/.config/ubuntu-setup/fonts.conf`。`apply` 和 `configure` 可选择字号及目标：`auto`、`ptyxis`、`gnome-terminal`、`gnome-desktop` 或 `instructions`。远程安装字体不会自动改变 SSH 客户端的显示字体。

## 开发环境 languages

| 脚本 | 能做什么 | 主要操作与限制 |
| --- | --- | --- |
| [`node`](../scripts/node.sh) | 通过系统软件源安装 Node.js 和 npm | `install`、`remove` |
| [`python`](../scripts/python.sh) | 管理系统开发依赖、uv、用户态 Python 版本、开发工具和包索引 | `install`、`remove`、`configure`；系统 Python 与用户态版本分开处理 |
| [`go`](../scripts/go.sh) | 安装 Go，配置工具目录、模块代理和开发工具 | `install`、`remove`、`configure`、`tools`、`update-tools` |
| [`java`](../scripts/java.sh) | 安装 OpenJDK，管理多个版本、默认版本和 `JAVA_HOME` | `add-version`、`remove-version`、`set-default`、`home`；切换默认版本时同时处理 `java` 与 `javac` |
| [`android`](../scripts/android.sh) | 管理 Android SDK 命令行工具、平台、构建工具、模拟器、NDK 等组件 | `add-package`、`remove-package`、`add-platform`、`remove-platform`、`setup-udev`；运行 `sdkmanager` 需要兼容的 JDK，SDK 许可须明确接受 |

### Python、Go 与 Java

Python 的 `install` 管理系统层的 pip、venv 和开发依赖；`remove` 保留系统 `python3`。uv 是用户态 Python 和工具管理器，相关操作包括：

- `install-uv`、`update-uv`、`remove-uv`。`remove-uv` 还会删除它管理的解释器、工具和缓存，不能当作仅删除一个可执行文件。
- `install-version <版本|latest>`、`remove-version <版本>`、`list-versions`、`upgrade-versions`。
- `set-default <版本>`、`clear-default`。设置默认版本会让 Shell 优先使用用户目录中的 `python` / `python3`，不替换 `/usr/bin/python3`；清除默认设置可恢复系统入口。
- `tools`、`update-tools`、`add-tool <名>`、`remove-tool <名>`，以及 `set-index <名|URL>`。

`configure --recommended` 安装基础开发依赖、uv 和 ruff；`--python <版本>` 额外安装用户态解释器，`--default-python <版本>` 还会设置默认入口。工具与版本操作以普通用户运行，只有系统包步骤提权。包索引配置涉及 `~/.config/pip/pip.conf` 和 Shell 中受管的 `UV_DEFAULT_INDEX` 设置。

Go 提供 `set-proxy`、`add-tool`、`remove-tool`、`update-tools`，内置工具包括 gopls、dlv、golangci-lint、goimports、staticcheck、gofumpt。`configure --recommended` 配置 `GOBIN` 路径、模块代理和推荐工具；代理通过 `go env -w` 保存到 `~/.config/go/env`。

Java 的安装基线是 JDK 17，可通过 `add-version <N>` 安装软件源中存在的其他版本。`set-default <N>` 成组切换 Java 工具并核对 `java`、`javac` 主版本一致；`home [<N>]` 只读返回 JDK 路径。`remove` 会卸载全部受管 OpenJDK JDK；仅移除一个版本应使用 `remove-version`。

### Android SDK

`android` 管理命令行 SDK；图形开发环境由单独的 `android-studio` 脚本管理。

- `install` 准备命令行工具和 platform-tools；`accept-licenses` 或 `--accept-licenses` 用于明确接受许可。
- `configure --recommended` 选择平台、构建工具和适用的模拟器组件；无图形环境或缺少 `/dev/kvm` 时跳过推荐模拟器。
- `add-package` 可选择 NDK、CMake、系统镜像等 SDK 包；`set-mirror` 配置下载镜像。非默认镜像会成为代码下载来源，需要单独核对可信度。
- `setup-udev [on|off]` 管理 USB 设备访问规则和 plugdev 组；新增组成员关系需要重新登录。
- `remove` 保留已下载的 SDK 数据；`purge` 会删除整个目标 SDK 目录，虚拟设备数据不在该删除范围内。

默认 SDK 位置为 `~/Android/Sdk`，环境变量和 PATH 通过 Shell 中的受管区段配置。组件能否运行仍取决于主机架构、JDK、图形环境和虚拟化条件。

## 编辑器 editors

| 脚本 | 能做什么 | 主要操作与限制 |
| --- | --- | --- |
| [`vscode`](../scripts/vscode.sh) | 安装和卸载 VS Code | `install`、`remove`；当前脚本使用 Microsoft apt 源或 snap 渠道 |
| [`cursor`](../scripts/cursor.sh) | 安装、更新和卸载 Cursor | `install`、`update`、`remove`；当前脚本下载官方 `.deb` |
| [`nvim`](../scripts/nvim.sh) | 管理 Neovim 与 LazyVim 组合，配置插件、主题、按键和开发工具 | `install`、`update`、`configure`、`update-plugins`；可在终端中使用 |
| [`pycharm`](../scripts/pycharm.sh) | 安装、更新和卸载 PyCharm | `install`、`update`、`remove`；当前脚本使用 snap 或校验后的压缩包 |
| [`android-studio`](../scripts/android-studio.sh) | 安装、更新和卸载 Android Studio | `install`、`update`、`remove`；当前脚本使用校验后的压缩包或 snap |

Neovim 的配置入口还包括主题、字体、插件增删与启停、LazyVim 扩展、leader 键、按键映射、编辑选项、自动命令，以及通过 Mason 安装语言服务等开发工具。配置位于 `~/.config/nvim`，使用 LazyVim 的扩展入口和受管文件或区段。

`swkit nvim set-default-editor` 可设置默认编辑器，`config-show` 查看受管配置，`config-reset` 备份后移除受管配置产物。`remove --purge` 还涉及 LazyVim 数据、状态和缓存，具体取决于配置是否由本工具创建。安装成功后仍需验证实际编辑、插件加载和语言工具。

其余编辑器为图形应用。SSH 安装与桌面启动、远程编辑是不同的验证步骤。

## 终端与容器 terminal

| 脚本 | 能做什么 | 主要操作与限制 |
| --- | --- | --- |
| [`docker`](../scripts/docker.sh) | 通过系统 `docker.io` 包安装 Docker，配置 docker 组并启动服务 | `install`、`remove`、`configure`；涉及系统权限及用户组变化 |
| [`ghostty`](../scripts/ghostty.sh) | 管理 Ghostty 终端、主题、字体、窗口选项及默认终端 | `install`、`remove`、`configure`、`default-terminal`；需要图形环境验证 |
| [`tmux`](../scripts/tmux.sh) | 安装终端多路复用工具，管理分屏、快捷键、主题和插件 | `install`、`remove`、`configure`、`install-tpm`、`uninstall-tpm`、`update-plugins` |

### Ghostty

`configure` 提供 `--theme`、`--font`、`--size`、`--opacity`、`--cursor`、`--padding`、`--copy-on-select` 等参数。主题通过本机 Ghostty 的主题清单核对，支持 `dark:…,light:…`；内置 Nerd Font 由 `fonts` 脚本安装。

偏好保存在 `~/.config/ubuntu-setup/ghostty.conf`，生成 `~/.config/ghostty/ubuntu-setup`，由主配置 `~/.config/ghostty/config` 的 `config-file=` 引用。已有主配置保留。

`default-terminal` 写入用户级 `xdg-terminal-exec` 选择文件，并在适用安装渠道下尝试注册系统 `x-terminal-emulator`；`default-terminal off` 撤销相关设置。实际快捷键是否打开 Ghostty，要在目标桌面验证。

### tmux

`configure` 的设置包括主题、状态栏位置与刷新间隔、鼠标、剪贴板、焦点事件、窗口编号、活动提示、标题、复制模式、前缀键、窗格与窗口导航、历史行数和按键等待时间。完整参数见 `swkit tmux help`。

TPM 是 tmux 的插件管理器。可以通过 `add-plugin <名|owner/repo|git-url>`、`remove-plugin <名>` 和 `update-plugins` 管理插件，或通过 `theme <名> [flavor]` 设置主题。内置插件清单包括 sensible、resurrect、continuum、yank、pain-control、vim-navigator、open、fzf、battery、cpu、prefix-highlight。

无参数的 `configure` 采用保守基线，不安装插件或重映射快捷键；`configure --recommended` 会安装 TPM、常用插件、catppuccin 主题并配置快捷键。配置写入 `~/.tmux.conf` 的受管区段，修改前备份，保留区段外内容；插件声明也放在主配置中，供 TPM 读取。

## AI 工具 ai

MCP 是让 Agent 连接外部工具的接口；下面的 MCP 配置属于相应工具，不是 `ubuntu-setup` 检查核心的服务接口。

| 脚本 | 能做什么 | 主要操作与限制 |
| --- | --- | --- |
| [`claude`](../scripts/claude.sh) | 安装 Claude Code，管理 MCP、插件市场、插件、Skill、默认编辑器和推理力度设置 | `install`、`remove` 处理 CLI；扩展与偏好另有操作，见下文 |
| [`codex`](../scripts/codex.sh) | 安装和卸载 Codex CLI | `install`、`remove`；查证和回复偏好由两个独立脚本管理 |
| [`codegraph`](../scripts/codegraph.sh) | 安装 CodeGraph，并配置它与 Agent 的连接 | `install`、`remove`、`configure`；项目索引仍需在目标项目中建立 |
| [`trellis`](../scripts/trellis.sh) | 安装 Trellis，在当前 Git 仓库初始化规格、任务和记忆文件 | `install`、`remove`、`configure`；配置作用于当前项目 |
| [`mattpocock-skills`](../scripts/mattpocock-skills.sh) | 为选定的多个 Agent 安装和更新 Matt Pocock Skills 合集 | `set-agents`、`add-skill`、`remove-skill`、`update`、`configure --recommended` |
| [`deepseek`](../scripts/deepseek.sh) | 下载固定模型、续传和校验文件，准备并控制独立模型服务 | `plan`、`install`、`background`、`stop-download`、`verify`、`configure`、`start`、`stop`；[部署条件与验收范围](deepseek.md) |
| [`antigravity`](../scripts/antigravity.sh) | [管理模块](manager-modules.md)提供 agy 偏好预览、合并和恢复。Ubuntu 独立核对 AppArmor | `status`、`plan`、`configure`、`restore`、`sandbox-plan`、`enable-sandbox`、`disable-sandbox`；[适用条件](antigravity-cli.md) |
| [`aider`](../scripts/aider.sh) | 安装独立 Aider 环境，把本机模型接为 Codex 可调用的代码修改工具 | `install`、`configure --root <目录>`、`status`；[配置与代码任务验证](aider-deepseek.md) |
| [`codex-research`](../scripts/codex-research.sh) | 配置 Exa、Context7 和全局查证规则 | `plan`、`configure`、`rules`；[查证配置 Skill](../modules/codex-manager/skills/codex-research-setup/SKILL.md) |
| [`codex-response`](../scripts/codex-response.sh) | 恢复回复标准与推理事件显示偏好 | `plan`、`configure`；[回复配置 Skill](../modules/codex-manager/skills/codex-response-setup/SKILL.md) |

查证、回复和证据配置需要[初始化 Codex 管理子模块](manager-modules.md)。CLI 安装器不依赖管理子模块。

### Claude Code 扩展与偏好

扩展操作以普通用户运行，MCP 和插件操作通过 Claude Code CLI 执行，默认使用用户范围；Skill 由脚本管理用户目录中的文件。

- MCP：`mcp-add`、`mcp-remove`、`mcp-search`；可选择内置条目，也可提供 stdio、HTTP 或 SSE 连接参数。
- 插件市场：`marketplace-add`、`marketplace-remove`。
- 插件：`plugin-install`、`plugin-remove`、`plugin-enable`、`plugin-disable`。
- Skill：`skill-install`、`skill-remove`；支持内置条目或 Git 仓库子目录，删除前备份，本工具自己的受管 Skill 受保护。
- 默认编辑器：`set-editor`、`clear-editor`，写入 `~/.claude/settings.json` 的 `env.EDITOR` / `env.VISUAL`。
- 默认推理力度：`set-effort`、`clear-effort`，管理 `effortLevel`。具体可用取值和生效范围须结合目标 Claude Code 版本验证。

### 多 Agent Skill 与本地模型

`mattpocock-skills` 通过 `skills` CLI 管理所选 Agent 的 Skill。目标清单保存在 `~/.config/ubuntu-setup/mattpocock-skills.conf`，当前推荐集合为 17 项；可以单独增删，卸载不使用会删除其他来源 Skill 的 `--all`。缺少 Node 时提示安装入口，不自动安装。

DeepSeek 使用固定模型与运行程序清单，需要显式指定独立挂载盘。它提供安装预览、后台续传、逐文件校验、CUDA 库准备、服务配置和启停；后台下载可跨终端关闭继续，不能跨重启自动续传。服务配置默认不启动，也不启用开机启动；停止服务保留模型，脚本不提供自动删除模型。

Aider 使用独立环境和允许的工作目录，连接本机 DeepSeek 完成代码任务。模型服务可访问、MCP 工具可发现、文件实际修改、修改后测试通过是不同的验证步骤，见 [Aider 说明](aider-deepseek.md)。

[项目 Agent `codex-manager`](../modules/codex-manager/docs/codex-manager.md) 管理本机 Codex。[`codex-sync`](../modules/codex-manager/skills/codex-sync/SKILL.md) 默认将本机 Codex 个人配置完整保存到本人 GitHub 私人仓库，也能只比较、从指定仓库恢复或按字段同步。查证与回复配置写入目标 `CODEX_HOME`，默认是 `~/.codex`，提供预览、备份及冲突处理。另有 [`codex-terminal-setup`](../modules/codex-manager/skills/codex-terminal-setup/SKILL.md) 处理滚动历史和 tmux 复制模式；它提供工作流程，**没有专用自动配置脚本**。通用 bootstrap 不自动启用这些偏好。

## 桌面应用 apps

| 脚本 | 能做什么 | 主要操作与限制 |
| --- | --- | --- |
| [`rime`](../scripts/rime.sh) | 安装 fcitx5 下的 RIME 输入法，管理方案、候选词数量和雾凇拼音 | `install`、`remove`、`configure`、`deploy`、`install-rime-ice`、`remove-rime-ice` |
| [`obsidian`](../scripts/obsidian.sh) | 安装、更新和卸载 Obsidian | `install`、`update`、`remove`；当前脚本下载官方发布的 `.deb` |
| [`wechat`](../scripts/wechat.sh) | 安装、更新和卸载微信 Linux 客户端 | `install`、`update`、`remove`；当前脚本下载官方 `.deb` |

RIME 提供 `add-schema`、`remove-schema`、`set-default-schema`；`configure` 可选择方案、默认方案和候选词数量，`deploy` 触发重新部署。内置方案包括简体拼音、朙月拼音、注音、五笔、仓颉和小鹤双拼。

脚本管理输入法环境 `~/.config/environment.d/ubuntu-setup-rime.conf`、RIME 配置 `~/.local/share/fcitx5/rime/default.custom.yaml` 和登录自启动 `~/.config/autostart/org.fcitx.Fcitx5.desktop`，修改前备份。环境设置需要重新登录，再验证目标应用内的输入与候选框。`remove` 只卸载 `fcitx5-rime`，保留 fcitx5、环境设置和数据。

## 检查、清理与迁移

这些功能不属于上述 Bash 脚本，使用独立入口：

| 功能 | 入口 | 范围与说明 |
| --- | --- | --- |
| 运行时预检 | `./ubuntu-setup runtime status --format json` | 选择已有 Python 3.10+；不自动安装运行时 |
| 能力查询 | `./ubuntu-setup capabilities --format json` | 读取检查规则、版本、输入、依据和限制，不采集机器或写档案 |
| 机器检查 | `./ubuntu-setup inspect` | 采集、存档、比较变化，保存 HTML / JSON；[检查范围](prototype.md) |
| 联网更新检查 | `./ubuntu-setup inspect --online --timeout 30` | 在临时目录核实软件源与更新；不更新系统索引或安装软件；[扩展检查](extended-checks.md) |
| 改进记录 | `./ubuntu-setup improvement --record <文件> --state-dir <私有目录>` | 校验并保存问题和候选修改记录，不自动修改代码；[记录格式](agent-integration-and-evolution.md) |
| 清理计划与执行 | `./ubuntu-setup cleanup` | 默认联网生成风险报告；删除还需指定计划与条目，且为永久删除；[清理流程](disk-cleanup.md) |
| 目录迁移 | `python3 scripts/storage_move.py` | 明确指定源目录、已挂载目标和私有记录；[复制、切换、验证与恢复](storage-migration.md) |

检查命令完成只表示报告已保存。读取结果时仍须保留失败、未知和等待验证的项目；声音、输入等实际使用结果不能由安装状态替代。
