# 管理机器上的 Codex

在受信任的 `ubuntu-setup` 项目中新开 Codex 会话，可以直接说「核对这台机器上的 Codex 安装来源和版本」或「把当前模型偏好保存下来，供换机恢复」。[codex-manager](../.codex/agents/codex-manager.toml) 管理独立 Codex CLI 和 ChatGPT 桌面版内置的本地 Codex。[codex-sync](../skills/codex-sync/SKILL.md) 处理个人配置迁移。两个入口随仓库提供，不安装到用户全局目录。

主会话按[项目指令](../AGENTS.md#本机-codex-管理)交接用户授权，由一名执行者操作。处理同步的子代理要直接读取 [SKILL.md](../skills/codex-sync/SKILL.md)，不能假设已收到主会话加载的正文。角色没有加载时，由主会话沿用本流程。只要求检查、编写工具或讨论做法时，不更改机器。操作前读[系统变更细则](system-change-policy.md)。

## 检查、维护与排障

1. 明确目标机器、用户、客户端和项目。区分独立 CLI、桌面应用及其内置引擎、远程工作区。检查操作系统、架构、可执行文件真实路径、包来源和版本。只读请求不启动交互会话或执行更新。若连临时文件也不能生成，只查文件和包元数据，说明未实际运行客户端。
2. **独立 CLI**。先用 `type -a codex`、`readlink -f "$(command -v codex)"` 和 `./swkit codex status` 查找多份安装。先确认命令是文件，再解析路径。没有可用命令时还要检查 PATH 之外的已有安装。需要安装时对照[官方 CLI 说明](https://developers.openai.com/codex/cli/)和[仓库安装器](../scripts/codex.sh)。`./swkit codex install --method native` 使用官方安装脚本，`--method npm` 使用 Node.js 包管理器。核对候选版本、依赖、来源、PATH 和 shell 启动文件影响。已有可用命令时安装器跳过，不用它进行升级或固定版本安装。
3. **升级与回退**。核对实际安装渠道、目标版本、旧版本能否重装和配置兼容性。独立发行版先看 `codex update --help`，确认该版支持[自更新](https://learn.chatgpt.com/docs/developer-commands?surface=cli#cli-codex-update)且目标适用再用 `codex update`。这可能重启后台服务并中断任务。npm 版沿用原安装范围和包管理器。桌面应用按目标机查实的发行渠道维护，核对包版本和内置引擎版本，不覆盖内置二进制。不能为了升级而先卸载、清空数据或关掉正在工作的会话。需要中断且未获授权时，先报告受影响的任务。
4. **验证**。独立 CLI 在新 shell 核对命令实际指向和 `codex --version`。桌面端分别记录应用包、内置引擎、实际新会话结果。仅执行内置二进制无法验证窗口内会话。安装、登录、默认模型加载、请求成功分开报告。真实模型请求、服务调用或重启按用户授权执行。
5. **配置排障**。确认各端启动环境中的 `CODEX_HOME`、项目及选中的配置。按[配置优先级](https://learn.chatgpt.com/docs/config-file/config-basic#configuration-precedence)检查启动参数、受信任的项目配置、命名配置、用户配置和受管限制。只提取相关键，不回显整个环境、配置、会话、凭据或调试上下文。检查 Skill 和角色时分别核对发现目录、项目是否受信任及新会话实际加载情况，不自行扩大信任。

日常设置只改用户指定的位置。未限定一端且已核实两端共用该设置时，先说明影响，再备份并修改一次，分别验证两端。仅指定一端时优先使用该端独立设置，无法隔离就先报告。用户只要求本机调整时，不更新仓库方案。

## 完整保存到私人仓库

在本项目里说「同步 Codex 配置」或使用 `$codex-sync`，默认把本机配置保存到本人的 GitHub 私人仓库。有变化时由主会话提交、推送到默认分支，再从 GitHub 读回。仅比较、仅保存本地、指定字段、指定恢复等限制优先。普通 Git 同步不触发此流程。具体交接和命令见 [codex-sync](../skills/codex-sync/SKILL.md#默认完整同步到私人仓库)。

### 识别目标与预览

需要 Python 3.11+、Git、Codex CLI 或桌面版内置引擎、登录本人账号的 GitHub CLI 和兼容的 v1 私人仓库。支持已有配套仓库，不会自动创建或公开仓库。在项目根目录用 `python3 -IB configs/codex-manager/save_github.py` 只预览。可附加 `--repo "$REPO"` 指定 GitHub 地址或 `OWNER/NAME`。不传时仅从本项目同级目录识别已有两份清单和配套模块的唯一 Git 副本，以其 origin 定位。没有唯一副本时向用户询问。项目不记录个人仓库名或地址。

[保存入口](../configs/codex-manager/save_github.py) 核实当前账号、所有者、私有状态、写权限和远端默认分支，以远端最新提交为基准。它复用[恢复入口](../configs/codex-manager/restore_github.py)的摘要检查，隔离运行审核过的 `save`、`verify` 和普通恢复，复查临时 HOME 零差异。不会安装插件、发起模型请求或覆盖现用配置。只预览不产生 Git 变更。

### 快照内容

| 位置 | 保存内容和用途 |
| --- | --- |
| `profile/` | 可迁移的模型、界面、Agent 等偏好，全局指令、用户级 Agent 和自建 Skill 文件，服务和插件配置清单。保留已核对的跨客户端工具、后台派工限制和 Antigravity 换机配方。 |
| `machine/manifest.json` | 记录同一提交中原始本机文件和共用文件的 SHA-256。与换机方案共用的内容直接引用 `profile/`，单独保存本机原始指令、快捷键和派工工具的差异。 |
| `machine/extensions.json` | [清点](../configs/codex-manager/machine_inventory.py)插件版本和显式开关、附带的 Skill 目录、内置及账号同步的 Skill 名称和偏好。客户端和市场提供的正文及运行包仍需在目标机获取。缓存存在不代表已经启用。 |
| `machine/antigravity/` | 记录本机插件包摘要、已核对的启动器和路径参数化的 MCP 模板，不因本机版本不同而降级换机方案。 |

默认恢复使用 `profile/`。本机清单用于核对原始差异，不会自动回装旧版。个人项目中的 Agent 和 Skill 由各项目维护。认证文件、认证命令、密钥、环境中的秘密、原始项目授权、会话、历史、记忆正文、日志、统计和缓存均不作为个人文件上传。只在私库保存经过筛选的服务设置。权限偏好供复核，不能直接沿用旧授权。检查导出清单中跳过的内容，包括软链和未支持的资源；缺少自建内容时不得声称完整。出现缺失、未核对的版本或敏感值时停止发布，不能绕过检查或用旧文件补齐后宣称本机一致。

### 发布与回退

`--prepare` 只在有变化时创建隔离 Git 副本并暂存指定文件。原私人副本即使有未提交改动也不会参与上传。审核暂存内容时包括新增文件，不输出私密正文。按 Skill 使用 `--check` 重新核对账号、分支、基准、快照和暂存字节。主会话正常推送后用 `--verify` 指定完整提交号，从 GitHub 重新下载并与当前本机比较。只有时间戳变化不提交。发布前发现版本变化时重新导出；发布结果不明时先核对远端。保留推送失败的本地提交供重试。

原私人副本只在同源、干净、无冲突且可快进时更新；不得覆盖用户改动或清理原有备份。回退已发布的版本时核对提交与后续编辑，按授权用新的提交撤销本次差异，不重写历史。完整保存不会把私人文件写入本项目的 `profile.json`。

## 从 GitHub 完整恢复

在受信任的 `ubuntu-setup` 项目根目录用包含本功能的 `dev` 分支新开 Codex 会话。说「帮我恢复 Codex 个人配置」，再给出个人配置仓库的 GitHub 地址或 `OWNER/NAME`。同一条消息已经指定来源时直接使用。缺少来源只询问仓库，不从项目的远端或历史记录猜测。主会话将已明确的来源和目标交给 `codex-manager`，执行顺序见 [codex-sync](../skills/codex-sync/SKILL.md#从-github-完整恢复)。

### 换机前提

- 在目标机准备 Python 3.11+（包括 `/usr/bin/python3`）、Git（支持 `git worktree add --orphan`）、[GitHub CLI](https://cli.github.com/manual/gh_api)、[Codex](https://developers.openai.com/codex/cli/)（支持插件和本地 app-server）、Node.js 20+ 和 [Antigravity CLI](https://antigravity.google/docs/getting-started/)（`agy`）。需要访问 GitHub 和上游插件归档。已有完整的本地插件副本时可以复用。
- 在新电脑上用有读取权限的账号登录 GitHub CLI，分别登录 Codex 与 Antigravity。遇到登录、项目未受信任或缺依赖时指出具体阻塞。登录由用户操作，授权后复查并接着做。不要复制别的机器的登录、令牌、项目授权、插件缓存、会话或统计。
- 完整恢复会在目标用户的 `CODEX_HOME`（默认 `~/.codex`）合并普通偏好，备份后替换同名全局指令、Agent、Skill 和用户工具。用户级 Skill 在 `~/.agents/skills`，派工工具在 `~/.local/bin`。保留其他资源、已有凭据和项目授权。配置的排版及注释可能变化。目标机有有效 `AGENTS.override.md`、禁用插件、同名服务或版本冲突时先处理冲突，不强行覆盖。

### 快照和执行

[恢复入口](../configs/codex-manager/restore_github.py) 使用 [GitHub 提交列表](https://docs.github.com/en/rest/commits/commits#list-commits)确定默认分支当前提交，再按完整提交号获取[只读 ZIP 归档](https://docs.github.com/en/rest/repos/contents#download-a-repository-archive-zip)。只接受名称匹配的私人仓库。检查提交号、文件路径、大小、类型和清单。只在本机临时目录使用通过核对的安装模块和快照，不执行下载仓库里的其他脚本或指令。公开项目不保存私人仓库名、个人偏好副本或登录数据。

支持配套的 v1 完整快照。仓库根目录需要 `sync.py`、`antigravity.py`、`agy_source.py`，以及 `profile/` 中的 `manifest.json`、`config.toml`、`service-setup.json`、`antigravity.json`、全局指令、路由 Agent 和两个派工工具。清单的 `sha256` 覆盖除清单本身之外的快照文件。安装模块、可执行工具和插件配方还需匹配本地 `PINS`。每组按列出的文件顺序拼接各自 SHA-256 的原始摘要，再对拼接结果取 SHA-256。单独更新偏好、指令和 Skill 后按正常流程更新清单即可。升级执行代码或插件配方时，维护者先审阅和隔离验证，再更新对应版本摘要，不直接采信远端给出的新值。

1. 预览时核对两个阶段。预览编号绑定仓库、提交、当前用户、目标目录与同名文件状态。它用于复查差异，不代替用户授权。应用时重新获取同一来源，预览失效就重新查看差异。
2. 已要求完整恢复时，先应用普通恢复，再应用 `antigravity`，最后复核零差异。后者用目标机解析的路径安装并启用 Antigravity MCP 2.14.2，保留沙箱和权限检查。不要再运行本仓库的字段恢复，也不要套用旧的停用 Gemini 模板。清单中的其他服务不会自动安装。
3. [运行检查](../configs/codex-manager/verify_gemini.py)分别核对独立 CLI 和桌面版内置引擎（已安装时）的启动配置、新会话规则、插件及两项 Skill，并通过 `agy_status` 核实连接和 Gemini 4 Neon 的 low、medium、high、xhigh 档位。内置引擎通过不代表已打开的桌面窗口已经刷新。只检查连接时不启动模型任务。
4. `codex-manager` 返回主会话。主会话在允许外发和使用额度的范围内执行 `--trial`，使用已登记的空 Git 工作树和合成输入，验证 medium 档的真实派工、终态和文件结果。演练由命令登记，失败时最多续接原会话一次。它不提交用户项目文件，不执行模型生成的代码。若要求不调用外部模型，只报告实际完成的检查。

### 中断与回退

每个有变更的阶段分别备份到 `~/.local/state/codex-config-sync/<时间>/`，以输出为准。只在本机保留备份。普通恢复成功但插件阶段失败时，说明已完成的部分，排除原因后重新预览，已匹配的文件不会重复写入。恢复完成后如只差登录或信任，解决后从连接检查恢复，不重写配置。

演练异常时保留工作树和登记编号。进入该工作树使用 `~/.local/bin/codex-antigravity list_runs` 和 `~/.local/bin/codex-antigravity get_run RUN_ID` 核对原任务，再查文件。未确认写入停止时不重复派发、不移除工作树。回退前核对各次备份的 `manifest.json` 及写入后摘要，按相反顺序还原仍匹配的文件。只清理本次新增且未被修改的内容，保留后续编辑和其他插件。

## 同步范围

指定本仓库方案或单项偏好时，[字段同步工具](../configs/codex-manager/sync.py) 使用 Python 3.11+，比较 `${CODEX_HOME:-~/.codex}/config.toml` 和[仓库方案](../configs/codex-manager/profile.json)。只读取用户文件中明确设置的字段，不推断客户端默认值。方案中的 `settings` 是扁平对象，例如 `agents.default_subagent_model` 对应 TOML 中 `[agents]` 表下的 `default_subagent_model`。

| 可选字段 | 含义 |
| --- | --- |
| `model`、`model_reasoning_effort`、`plan_mode_reasoning_effort` | 主模型、日常与规划模式的推理强度 |
| `model_reasoning_summary`、`model_verbosity`、`hide_agent_reasoning` | 推理摘要、回答详略、是否隐藏推理事件 |
| `agents.default_subagent_model`、`agents.default_subagent_reasoning_effort`、`agents.max_concurrent_threads_per_session` | 子代理默认模型、推理强度及单会话并发上限 |

工具只接受限定的 GPT 型号格式、列举的档位、布尔值和 1–128 的并发上限。该范围是本工具的选择。目标客户端支持哪些值还要核对[模型与配置说明](https://learn.chatgpt.com/docs/config-file/config-reference)、账号、版本和受管限制。例如遇到[旧别名](https://learn.chatgpt.com/docs/agent-configuration/subagents#global-settings) `agents.max_threads` 时，先确认迁移办法，不让新旧键竞争。不能只看命令返回成功来判断模型存在。

下面的命令都从仓库根目录执行，只预览。保存和恢复按 [Skill](../skills/codex-sync/SKILL.md) 处理。用户明确授权写入后，给对应的 `save` 或 `restore` 命令加 `--apply`。指定的来源优先，未选项保留，不按修改时间决定方向。预览与应用分别读取文件，工具只在同一次执行期间复查变化。如果两次命令之间有人改过文件，先重新预览。

```sh
python3 -B configs/codex-manager/sync.py diff
python3 -B configs/codex-manager/sync.py save --field model --field model_reasoning_effort
python3 -B configs/codex-manager/sync.py restore --field model
python3 -B configs/codex-manager/sync.py restore
```

按字段保存只更新当前工作树的方案文件，Git 提交、推送与在另一台机器上拉取需要单独的操作范围。换机前核对目标工作树确实含有所选方案。不要复制整个配置目录、凭证、登录状态、项目记录、会话、权限、插件命令或机器专属路径。不要把本机的全局指令整份反写到仓库。

使用普通用户权限和无软链的绝对路径，将用户配置与私有备份放在本仓库外。恢复支持顶层和普通 `[agents]` 表里的单行标量。遇到需要改写内联表、点分键或多行值的情况，保留原文，报告具体字段，不把整个文件重新序列化。

### 专项配置

用户要求迁移下列内容时，按已有流程逐项预览和处理。仅要求同步个人方案时不顺带启用这些能力。同一文件按顺序修改，每次写入后重新预览后续步骤。注意空的 `AGENTS.override.md` 与已有 `AGENTS.md` 可能让不同工具选择不同文件。核对新会话实际加载的指令，保护已有定制。

| 内容 | 入口与注意事项 |
| --- | --- |
| Exa、Context7 和查证规则 | [codex-research-setup](../skills/codex-research-setup/SKILL.md) 的 `./swkit codex-research plan`。只要规则时用 `./swkit codex-research rules plan`，不要迁移连接凭据。 |
| 回复与显示偏好 | [codex-response-setup](../skills/codex-response-setup/SKILL.md) 的 `./swkit codex-response plan`。它会设置 `hide_agent_reasoning = true`。若个人方案相反，先厘清以谁为准，不能按执行顺序覆盖。 |
| 证据与长期记录规则 | [agent-evidence-setup](../skills/agent-evidence-setup/SKILL.md) 使用 `./swkit agent-evidence plan --target codex`。配置也须指定 `--target codex`，避免改动 Claude Code。此参数不能隔离桌面版与 CLI，两端共享指令时仍会一起生效。仅检查 Codex 用 `python3 skills/agent-evidence-setup/scripts/setup.py status --target codex`。 |
| 终端和 tmux | 按 [codex-terminal-setup](../skills/codex-terminal-setup/SKILL.md) 核对实际终端、滚动历史与按键，单独验证交互。 |
| 模型分派规则与角色 | 核对[分派模板及目标版本](../configs/codex-routing/README.md)。先确认当前检出包含相应部署工具和所需插件。缺少时报告缺项，不直接覆盖全局配置或自行启用外部服务。 |

## 备份与回退

有变化的既有目标在写入前备份到目标用户的 `~/.local/state/codex-manager/` 下。备份可能含密钥，只能留在本机。输出只列必要路径、字段名和结果。新建文件没有旧副本。预览、空方案恢复和重复应用相同值无需备份。

失败或撤销时核对目标路径、备份、当时写入的字段和当前值。只恢复这次改动且此后未再修改的部分，保留之后的修改。新建文件只有在核实无后续改动且获准移除后才可删除。不能确认时保留现场。专项配置使用各自的备份和恢复方法。配置回退无法回退程序版本。

## 验证

在仓库根目录执行 `python3 -B -m unittest discover -s tests -p 'test_codex_*.py' -v`。测试使用临时用户目录。入口测试通过原生 `codex debug prompt-input` 检查项目内外的[角色](https://learn.chatgpt.com/docs/agent-configuration/subagents#custom-agents)、[Skill](https://learn.chatgpt.com/docs/build-skills) 与委派指令。缺少客户端时跳过相应检查。该测试不发送模型请求，不能证明实际分派或桌面窗口已刷新。

按字段同步时，先比较指定字段。保存后复核仓库差异和未选项，恢复后在目标客户端新会话验证。若只做文件测试，明确说明尚未验证的客户端、账号和功能。

### 已验证的入口

独立 CLI `0.180.0` 与 ChatGPT 桌面版内置引擎 `0.179.0` 在临时用户目录下都能发现项目内的角色与 Skill，离开项目后两者均不出现在列表中。另用 `codex exec --ephemeral --json --sandbox read-only --subagents` 接入本机回环地址上的模拟模型服务。服务返回指定的 `spawn_agent` 调用，两个引擎都成功创建了带有角色指令的子代理，子代理输入不含父任务的测试标记。显式使用 `$codex-sync` 时，主会话加载了 Skill 正文，子代理只收到可用 Skill 列表。

上述模拟响应指定了角色，只覆盖客户端的发现、启动与上下文隔离。

### GitHub 完整恢复的验证范围

在 Ubuntu 上用 Codex CLI `0.180.0`、桌面版内置引擎 `0.180.0-alpha.5.1`、Node.js `22.22.1` 和 `agy` `1.6.4` 做了分项验证。

- 在全新只读 CLI 会话输入「帮我恢复 Codex 个人配置」会追问仓库。另一次提供示例仓库并限定只预览时，观察到管理角色交接。实际账号、客户端和项目指令会影响自然语言选择。
- 从私人仓库下载完整快照，使用独立 HOME 和自定义 CODEX_HOME 恢复并复查零差异。两端的新会话均能发现派工指令和 Skill，已连接的 MCP 能调用 `list_runs`。未迁移登录和项目授权。
- 使用已有登录在单独的空工作树完成 medium 档合成派工并独立验收文件。其他档位只核对可用清单。未在第二台实体机操作桌面窗口，未把这些分项实测当作所有新机器上的运行保证。

离线测试使用合成快照和模拟派工，不需要私人仓库或模型额度。运行全仓测试时，存储迁移用例要求测试临时目录与 `/` 在同一文件系统。若 `/tmp` 单独挂载，可在确认 `/var/tmp` 满足条件后执行 `TMPDIR=/var/tmp python3 -B -m unittest discover -s tests -q`。
