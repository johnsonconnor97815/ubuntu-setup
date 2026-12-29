# Antigravity、Codex 与 Pi 管理子模块

从 `ubuntu-setup` 根目录启动 Codex，仍可直接调用 `antigravity-manager`、`codex-manager`、`pi-manager` 和配套 Skill。三个模块可以单独安装或升级。本文中的安装只涉及 Git 检出，不配置本机客户端。

| 子模块 | 内容 | 父仓保留的部分 |
| --- | --- | --- |
| [antigravity-manager](../modules/antigravity-manager/README.md) | agy 与桌面 App 管理、账号隔离、偏好合并与恢复、`antigravity-setup` | Ubuntu 的 `swkit antigravity` 入口和提权接口 |
| [codex-manager](../modules/codex-manager/README.md) | Codex CLI 与桌面版管理、个人配置同步、插件安装和 Gemini 派工、查证与回复、终端、Codex 和 Claude Code 共用的证据规则 | Codex 与 tmux 安装器、Ubuntu 查证安装与旧版迁移入口、`swkit`、[Ubuntu 兼容入口和历史对照](../configs/codex-routing/README.md) |
| [pi-manager](../modules/pi-manager/README.md) | Pi CLI、Pi Desktop 管理、配置方案、三平台重置工具和 `pi-reset` Skill | `./pi-reset` 转发入口、Linux 桌面安装器、Strata 模板 |

Ubuntu 检查、安装、更新评审、RIME、Zsh 和依赖 Ubuntu 脚本的 Claude 扩展管理仍由父仓维护。三个管理模块不会自动安装到用户全局目录。保存个人配置的仓库与这些源码仓库分开，不能用模块的 origin 作为个人配置来源。

## 用 GitHub 设备授权恢复三个模块

[统一入口](../scripts/manager-recovery.py)对三个模块共用一次 GitHub 设备授权，先核对全部三个模块再执行。缺少任一模块时按[首次检出](#首次检出和更新)核对来源与权限，保护已有编辑后只初始化缺失的模块。单独部署时从对应模块根运行 `python3 -IB github_recovery.py`。请先读[首次接入和权限配置](../modules/codex-manager/docs/github-recovery.md)。私有模块已随附两个 GitHub App 的公开 Client ID。换用其他账号时须注册自己的 App 并更换标识。旧快照不能自动变成新格式。须先在原电脑明确授权并成功建立新备份，才能在另一台电脑恢复。

```sh
# 原电脑，仅检查初始化条件
python3 -IB scripts/manager-recovery.py setup --bootstrap-gh
# 仅首次建档，明确授权后才发布受支持的加密配置
python3 -IB scripts/manager-recovery.py setup --bootstrap-gh --apply --enable-backup
# 已登记的电脑做日常备份
python3 -IB scripts/manager-recovery.py backup --apply
# 新电脑使用只读恢复 App，先在同一进程预检，再应用
python3 -IB scripts/manager-recovery.py restore --apply
```

三份受支持的配置和静态密钥各自加密。程序不登录第三方客户端、不安装软件，也不搬运 OAuth 登录缓存。新机需要继续备份时，恢复命令加 `--enable-backup`。不加 `--apply` 的建档和备份也读取并校验源。没有可用内容、签名不符或未初始化会阻止发布。统一建档和备份先为全部模块生成待发布的数据，再逐仓复核和发布。各库的提交独立，网络中断时检查 `published_managers` 和相应仓库的 `current.json`。发布结果不明时先查远端，避免重复初始化。

恢复先核对全部备份、地址绑定、目录和目标状态，再按同批预览重查和写入。失败时尝试逆序回滚已写入配置，保留运行记录和已有文件备份。退出码 1 时检查 `stage`、`rollback` 与 `journal`。退出码 2 表示配置阶段已经完成，逐项查看 `backup_enrolled`，修复钥匙串后重新登记。目录规则、回滚失败和中断处理见[共用说明](../modules/codex-manager/docs/github-recovery.md#恢复范围与失败处理)。旧版 Gist、旧凭据和已有私库历史不会自动清理。

### 维护与验收

公共实现以 Codex 模块根的 `github_recovery.py`、`recovery_core.py`、`recovery_setup.py`、`recovery_writer.py`、`recovery_transaction.py`、`recovery_github.py` 为源。独立发行的另外两个模块附同版本文件，统一入口启动前检查一致性。每个模块的 `recovery_adapter.py` 单独保护自己的配置范围。

[隔离验收脚本](../scripts/check-manager-recovery.py)只用合成样本和临时用户目录。真实联网验收前须授权使用本人私有的 `agent-recovery-check` 与 `agent-key-vault`，并核对两个专用 App 的仓库权限。首次 `seed` 只创建验收目录下的新对象，已有版本保留。另起进程的 `readback` 仅证明当前 gh 登录能读回并恢复。

`roundtrip` 和 `device` 清空用户环境后通过 GitHub 设备授权登录，只检查三个个人配置库的元数据，不访问其中的文件。验收要求两个 App 均选中三个个人配置库和验收库，恢复 App 另选密钥库。`roundtrip` 先用恢复 App 尝试在验收库创建一个唯一的无敏感内容标记，要求 GitHub 返回 403 且标记不存在。恢复三个样本后关闭登录，仅在内存中保留样本签名能力。随后在另一临时目录用备份 App 确认密钥库和已知样本分片返回 404，再更新验收库的三个加密样本并逐个读回。最后另起进程运行 `device`，只登录恢复 App 一次，核对三个恢复版本与刚发布的版本一致。实际换机无需运行验收脚本。

```sh
python3 -B -m unittest discover -s tests -p test_manager_recovery.py -v
python3 -IB scripts/check-manager-recovery.py seed
python3 -IB scripts/check-manager-recovery.py readback
python3 -IB scripts/check-manager-recovery.py roundtrip
python3 -IB scripts/check-manager-recovery.py device
```

### 2026-12-29 UTC 换机与权限实测

在 Ubuntu、Python 3.12.3、cryptography 41.0.7 上完成了以上合成样本验收。两个私有 GitHub App 都使用设备授权，关闭 Webhook。恢复 App 对五个选定库只有 Contents 和 Metadata 读取权限。它可以恢复三个样本，向验收库写测试标记时 GitHub 返回 403，复查没有该文件。备份 App 仅对四个选定库具有 Contents 读写和 Metadata 读取权限。它访问密钥库及三个已知存在的验收分片均收到 404，向验收库发布三个新版本并读回成功。

随后在另一进程中使用 Bubblewrap 隐藏宿主用户目录，只读挂载源码，使用空白临时用户目录。一次 GitHub 设备授权后，三个恢复版本的完整摘要分别与刚发布的版本相同。Codex 的服务商和 MCP 静态密钥、Pi 的模型和静态密钥、Antigravity 的偏好和静态密钥均与样本匹配。未输入 API 密钥或解密口令，未恢复会话缓存。该测试使用内存中的合成备份签名，未测试系统钥匙串持久登记、其他物理电脑、真实配置迁移或模型服务调用。专用 App 的权限限制不改变账号所有者及其他已授权凭据的权限。

### 离线跨系统验收

先在三个独立模块分别运行 `python3 -IB -X utf8 .github/recovery_matrix.py produce 输出目录`，该目录只用于合成数据。三份同平台产物集中后，在父仓根运行 `python3 -IB -X utf8 modules/codex-manager/.github/recovery_matrix.py local 输出目录`。收齐三平台九份原始 JSON 后，把 `local` 改为 `combined`。测试使用真实加密、适配器和文件写入，设备登录、远端存储与签名缓存使用离线替身。测试需在没有相应桌面进程的隔离环境执行，不要终止用户进程。

每个私库工作流从 Linux、macOS、Windows 分别生成两种目录布局的合成备份，下载本次运行的产物执行另外两个来源的恢复。每个私库仅在自己的运行器部署本模块和公共代码，其余两模块是标记清楚的替身。父仓 `combined` 则加载三个真实适配器。父仓入口的测试副本位于模块 `.github/manager-recovery.py`，由父仓测试按字节检查。

## 首次检出和更新

父仓公开，三个模块均为私有。只需要 Ubuntu 基础功能时可普通克隆，无需初始化。执行下面命令的账号须能读取对应私库。在父仓库根运行，可省略不需要的路径。

```sh
git submodule update --init -- modules/antigravity-manager modules/codex-manager modules/pi-manager
git submodule status
```

更新父仓后也用同一命令检出父仓锁定的版本。若模块有未提交改动，先在子模块内检查工作区并保护改动，不使用强制检出。缺访问权限时，保留当前版本，先核对本机 Git 登录和私库授权。公开发布父仓变更时，模块名称、仓库地址、提交号和入口说明对外可见，私库内容仍需授权。

初始化后在父项目新开会话。可要求「让 antigravity-manager 只检查安装位置和版本」「让 codex-manager 只校验仓库的字段方案」或「让 pi-manager 只校验 Pi 方案，不操作本机」。主会话遵循[委派规则](../AGENTS.md#管理-agent-和-skill)，角色入口要求先读对应模块的完整指令。Ubuntu 专用命令从父仓根调用，模块内相对命令从对应子模块根执行。父仓根的只读验证示例为

```sh
python3 -IB modules/antigravity-manager/manage.py status
python3 -B modules/codex-manager/configs/codex-manager/sync.py check
python3 -B modules/pi-manager/configs/pi-manager/check.py
python3 -B -m unittest discover -s tests -p test_manager_modules.py -v
```

最后一项在临时用户目录核对入口、缺模块时的提示和项目内外发现范围。没检出模块时跳过相应命令测试，缺少 Codex 时跳过发现检查。子模块自身的隔离回归见各自 README。检查结果不能代替实际安装或登录后的行为。

## 其他父项目

在 macOS 或 Windows 项目中可只添加一个模块。三个模块首次接入时都使用默认分支 `main`，之后由父仓提交锁定具体版本。以 Git 仓库根为工作目录，按需执行下列命令。

```sh
git submodule add https://github.com/johnsonconnor97815/antigravity-manager.git modules/antigravity-manager
git submodule add https://github.com/johnsonconnor97815/codex-manager.git modules/codex-manager
git submodule add https://github.com/johnsonconnor97815/pi-manager.git modules/pi-manager
```

1. 将选中模块的 `host/` 中的普通文件按相对路径合入父仓，包含隐藏目录 `.codex/agents/`、`.agents/skills/` 和 `.claude/skills/`。若有同名入口，先核对差异，不覆盖已有定制。仅添加 Git 子模块不会在父项目根自动注册这些入口。
2. 将模块 README 中的主会话委派规则合入父仓的 `AGENTS.md`。保留项目原有规则。无需复制 Ubuntu 的系统脚本、全局配置或用户数据。
3. 将父仓入口、`.gitmodules` 和子模块指针一起版本管理。在父仓新开会话复核实际发现和只读命令。入口不依赖软链，Linux、macOS 和原生 Windows 的执行能力仍需分开验证。

## 三平台的使用范围

管理逻辑只保存在对应子模块。每个模块都有自己的文件与平台适配代码，单独接入时无需另一个模块。父仓只保留入口和 Ubuntu 安装、旧版迁移等宿主操作。Ubuntu 查证入口通过 [CLI 转换脚本](../scripts/codex-research-bridge.py) 复用模块的规则合并、冲突判定和服务地址校验。

从父仓根执行下列只读命令。macOS、Linux 用 Python 3.11+ 的 `python3`，原生 Windows 在 PowerShell 把 `python3` 换为已核实的 `py -3` 或 `python`。只用 Pi 时 Python 3.10+ 即可。不要混用 WSL 与 Windows 原生用户目录。

| 操作 | 命令 |
| --- | --- |
| Antigravity 预览已有配置 | `python3 -IB modules/antigravity-manager/manage.py plan` |
| Codex 字段比较 | `python3 -B modules/codex-manager/configs/codex-manager/sync.py diff` |
| 查证规则和连接配置预览 | `python3 -B modules/codex-manager/skills/codex-research-setup/scripts/research_setup.py plan` |
| [插件与 Gemini 派工](../modules/codex-manager/configs/codex-routing/README.md)预览 | `python3 -IB modules/codex-manager/configs/codex-manager/setup_dispatch.py plan` |
| 回复规则预览 | `python3 -B modules/codex-manager/lib/codex_response.py plan` |
| 证据规则预览 | `python3 -B modules/codex-manager/skills/agent-evidence-setup/scripts/setup.py plan` |
| Pi 共享偏好或桌面偏好预览 | `python3 -B modules/pi-manager/configs/pi-manager/restore.py shared` 或将 `shared` 换成 `desktop` |
| Pi CLI 重置范围预览 | `python3 -B modules/pi-manager/pi-reset` |

Codex 换机请按[可移植流程](../modules/codex-manager/skills/codex-sync/SKILL.md#跨系统保存与恢复)选择同一版快照。预览及恢复时加 `--with-dispatch`，可在 Linux、macOS 和 Windows 从模块安装固定版本的 Antigravity 和派工工具。单独使用 `--portable` 只迁移支持的偏好、指令、个人 Agent 和 Skill，插件清单只供核对。Linux v1 保留原安装器。终端设置按[实际终端](../modules/codex-manager/skills/codex-terminal-setup/SKILL.md)分别处理。Pi 先核对[实际配置路径](../modules/pi-manager/docs/pi-manager.md#平台与路径)，只恢复桌面设置不能运行 CLI 重置。

Antigravity 在模块根执行 `python3 -IB -X utf8 .github/native_tests.py` 和 `node --test tests/account.test.cjs`。原生任务限时四分钟，版本间分发件的校验与更新见[模块发布说明](../modules/antigravity-manager/README.md#开发与发布)。

Codex 和 Pi 三平台可在相应模块根执行 `python3 -B -m unittest discover -s tests -p "test_native_*.py" -v`。每个私库的原生测试只在适配分支推送且提交说明带 `[native]` 时启动，默认 macOS、Windows 各一个任务，每项限 5 分钟。Codex 模块的提交同时带 `[windows]` 时只测 Windows。

### Antigravity 独立接入验证

Antigravity 的 `04c4484` 在 Ubuntu、[macOS](https://github.com/johnsonconnor97815/antigravity-manager/actions/runs/52252083132/job/161585484790) 和 [Windows](https://github.com/johnsonconnor97815/antigravity-manager/actions/runs/52252083132/job/161585485138) 上分别通过 59、59、54 项 Python 测试，每个平台另通过 2 项 Node.js 测试。Windows 跳过 5 项涉及 POSIX 权限或软链的测试。在 Windows 上，路径和打开的文件句柄分别检查读前读后的元数据，两者之间核对文件身份、类型、大小和链接数。测试使用临时配置与模拟的 `agy`，未安装桌面 App 或使用云端账号。

普通 `agy` 配置与 Codex 派工目录分别检查。Ubuntu 本机的终端报告 API Key，派工目录报告 Google OAuth。独立 CLI 和桌面内置 Codex 都能查到四个档位。另在只检出 codex-manager 的环境用 CLI 0.180.0、插件 2.14.2 和模拟的 `agy` 完成派工和原会话续接。此次没有在 macOS 或 Windows 上用真实账号派工。

### Codex 的 Google 账号派工

[账号启动脚本](../modules/antigravity-manager/lib/google_account.cjs)由 antigravity-manager 维护。codex-manager 的新版安装和 `--with-dispatch` 恢复共用[锁定版本的分发件](../modules/codex-manager/configs/codex-routing/google_account.cjs)，可独立运行。它只在 Codex 插件及子进程中切换目录，检查系统凭据服务中的 Google 登录。直接执行 `agy` 保留原有的 API 配置。没有确认 Google OAuth 时不会回退到 API Key。平台路径、预览、升级和回退见[安装说明](../modules/codex-manager/configs/codex-routing/README.md)。

Ubuntu 使用临时用户目录，从 `12269b8` 的 2.14.2 安装升级，核对市场与缓存备份、重复安装、父目录自定义 API 配置和两端的加载结果。在本机 Google 登录下，独立 CLI 0.180.0 通过 `verify_gemini.py --trial --verify-resume` 完成真实派工。两轮均为 `gemini-4-neon-medium`，会话 ID 和工作树相同，`resumed=true`。更换合成输入后计算结果从 215 变为 218，文件摘要前后衔接。桌面内置引擎 0.179.0 只检查加载。

三平台的离线测试都使用真实 Codex CLI 和插件，使用模拟的 `agy` 验证账号类型、原始配置保留、登录检查、档位查询、派工和原会话续接。测试还确认 API Key 登录即使返回成功，也无法通过 Google 账号检查。macOS 和 Windows 未使用真实账号。

| 验证环境 | 通过 | 按平台跳过 |
| --- | ---: | ---: |
| Ubuntu 全量回归，`1b05b27` | 279 | 3 |
| [macOS，`82da03e`](https://github.com/johnsonconnor97815/codex-manager/actions/runs/52242110199/job/161553715515) | 183 | 4 |
| [Windows，`1b05b27`](https://github.com/johnsonconnor97815/codex-manager/actions/runs/52242745931/job/161555751419) | 181 | 6 |

首次 Windows 测试对 `node.EXE` 和 `node.exe` 按字符串比较失败，改用文件身份比较后复测通过。两个提交之间只调整了该断言。父仓 261 项、旧派工入口 49 项通过。

### 初版插件安装和 Gemini 派工验证

[codex-manager 12269b8 原生测试](https://github.com/johnsonconnor97815/codex-manager/actions/runs/52217307721)在 macOS 通过 168 项、跳过 4 项，在 Windows 通过 167 项、跳过 5 项。跳过项均有平台限定。Windows 并发创建统计目录、文件锁和关闭通信管道的问题修复后已复测通过。两个系统都完成了下述插件安装和离线派工验证。

在 Codex 模块根运行 `python3 -B -X utf8 .github/native_tests.py --plugin-smoke`，需要 Python 3.11+、Git、Node.js 20+、npm、Go 和 npm 下载权限。脚本使用临时目录，安装真实的 Codex CLI 0.180.0 和 Antigravity MCP 2.14.2，检查插件列表、两项 Skill 和派工规则加载、四档模型列表、中文派工、原会话续接、统计记录、可移植配置保存和 `--with-dispatch` 恢复。个人仓库使用测试数据，agy 使用离线测试程序。没有使用个人凭据、调用真实 Gemini 模型或验证桌面窗口。上游将 [Windows 支持](https://github.com/PyModel/antigravity-mcp/blob/v2.14.2/README.md#requirements)标为实验性。

Ubuntu 的 Codex 模块全量回归通过 264 项，跳过 3 项 Windows 专用测试。父仓另通过 261 项，旧派工入口通过 49 项，其中 44 项复用模块用例。还用本地测试市场验证了独立插件的安装、状态和重复执行，用本机 agy 验证了安装器的命令行选项检查。上述测试均未向用户目录部署插件。

### 初次拆分与可移植数据验证

| 子模块版本与原生任务 | macOS 通过 / 跳过 | Windows 通过 / 跳过 | Ubuntu 通过 / 跳过 |
| --- | --- | --- | --- |
| [codex-manager 79d22d7](https://github.com/johnsonconnor97815/codex-manager/actions/runs/52212235627) | 49 / 2 | 50 / 1 | 144 / 2 |
| [pi-manager 4b55d3b](https://github.com/johnsonconnor97815/pi-manager/actions/runs/52211972346) | 28 / 4 | 30 / 2 | 64 / 4 |

两个私有任务使用 Python 3.12 和原生系统的临时文件，跳过项均有对应系统限定。Windows Codex 测试在测试进程内让新文件归当前账户所有，结束后恢复原有默认属主。生产入口仍拒绝无法验证归属的文件。原生测试包括写入和备份、重复执行、链接和目录联接拒绝、删除前中止与回滚。Pi 的清理只针对合成文件，进程查询单独实测。Codex 的个人仓库使用模拟数据和本地 Git，不触及真实个人副本。

Ubuntu 数字包括两个模块的全量 Python 回归。父仓另跑 `python3 -B -m unittest discover -s tests -q`、`bash test/codex_research_test.sh` 和 `bash test/meta_test.sh`。用独立 CLI 0.180.0 和桌面内置引擎 0.179.0 配合本地模拟响应，在父仓验证了两个角色的启动与上下文隔离。另建两个只接入单个模块的临时父仓，分别验证 CLI 角色启动与只读方案检查。初次拆分时未在 macOS 或 Windows 安装实际客户端、测试登录、调用付费模型或操作用户的个人配置。

## 独立升级与回退

先检查 `git -C modules/codex-manager status --short --branch` 和父仓的 `git diff --submodule=log`。修改逻辑和配置方案时在模块的开发分支完成审查与测试，先发布子仓提交。父仓获取该提交后，复核 `host/` 与父仓入口差异，在父仓执行回归，再记录新指针。Antigravity 和 Pi 的步骤相同，可以独立选择版本。

回退时先保护本地修改，恢复父仓上一个兼容的模块指针和配套入口，再按上文的 `git submodule update` 检出锁定版本。Git 回退不会还原已写入的个人配置，也不能恢复被重置的数据。
