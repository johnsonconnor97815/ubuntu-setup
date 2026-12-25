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

## 同步范围

[同步工具](../configs/codex-manager/sync.py) 使用 Python 3.11+，比较 `${CODEX_HOME:-~/.codex}/config.toml` 和[仓库方案](../configs/codex-manager/profile.json)。只读取用户文件中明确设置的字段，不推断客户端默认值。方案中的 `settings` 是扁平对象，例如 `agents.default_subagent_model` 对应 TOML 中 `[agents]` 表下的 `default_subagent_model`。初始方案为空。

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

保存只更新当前工作树的方案文件，Git 提交、推送与在另一台机器上拉取需要单独的操作范围。换机前核对目标工作树确实含有所选方案。不要复制整个配置目录、凭证、登录状态、项目记录、会话、权限、插件命令或机器专属路径。不要把本机的全局指令整份反写到仓库。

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

实际使用时，先比较指定字段。保存后复核仓库差异和未选项，恢复后在目标客户端新会话验证。若只做文件测试，明确说明尚未验证的客户端、账号和功能。

### 已验证的入口

独立 CLI `0.180.0` 与 ChatGPT 桌面版内置引擎 `0.179.0` 在临时用户目录下都能发现项目内的角色与 Skill，离开项目后两者均不出现在列表中。另用 `codex exec --ephemeral --json --sandbox read-only --subagents` 接入本机回环地址上的模拟模型服务。服务返回指定的 `spawn_agent` 调用，两个引擎都成功创建了带有角色指令的子代理，子代理输入不含父任务的测试标记。显式使用 `$codex-sync` 时，主会话加载了 Skill 正文，子代理只收到可用 Skill 列表。

这次演练验证了客户端的发现、启动与上下文隔离。模拟响应指定了角色，未测试在线模型能否自行选择角色，也未操作桌面窗口或升级程序。
