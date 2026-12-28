# Antigravity CLI 日常配置

用于已经安装并登录的 `agy`，减少常规开发中的权限打断和界面噪声。配置以[官方 CLI 最佳实践](https://antigravity.google/docs/cli/best-practices/)和[配置参考](https://antigravity.google/docs/cli/reference/)为依据，核对时间为 2026-11-26。不是第三方登录代理，也不改变订阅的计费方式。

[独立私有模块](../modules/antigravity-manager/README.md)提供三平台通用命令。Ubuntu 的 `status`、`help` 和 `meta` 可独立使用；其余操作先运行 `git submodule update --init -- modules/antigravity-manager`。升级、账号和模型检查详见[管理指南](../modules/antigravity-manager/docs/operations.md)。

## 预设与使用

预设只维护在 [`modules/antigravity-manager/configs/recommended.json`](../modules/antigravity-manager/configs/recommended.json)，通过 [`scripts/antigravity.sh`](../scripts/antigravity.sh)合并到当前用户的 `~/.gemini/antigravity-cli/settings.json`。机器上的唯一配置是合并后的文件，预设不包含账号、凭据、绝对项目路径或整份个人设置。

```bash
./swkit antigravity plan
./swkit antigravity configure
./swkit antigravity status
```

| 设置 | 目标值 | 用途 |
| --- | --- | --- |
| `agentMode` | `auto` | 工作区编辑自动进行，常规命令自动审批 |
| `enableTerminalSandbox` | `true` | 启用终端沙箱；Auto 本身也会启用 |
| `toolPermission` | `proceed-in-sandbox` | 切到其他模式时，沙箱内命令仍可自动执行 |
| `verbosity` | `low` | 折叠工具活动，保留回复 |
| `notifications` | `true` | 完成或需要处理时通知 |
| `showTips` / `showFeedbackSurvey` | `false` | 隐藏使用提示和反馈调查 |

模型、推理强度、已有权限规则、工作区、状态栏、MCP、插件和其他配置原样保留。权限中的 `deny`、`ask` 以及组织策略仍可覆盖 Auto。不会启用 `always-proceed` 或 `--dangerously-skip-permissions`，也不自动追加通配命令授权。

## 条件与验证范围

偏好操作需要 Python 3.11+ 和已有配置文件。预览与恢复不调用 agy，应用时要求 `agy 1.5.7+`（当前限定 `1.x`）。AppArmor 专用操作还需要 `jq` 与 `apparmor_parser`。脚本不安装或升级依赖。`status` 只检查 CLI 是否存在并显示版本，不表示配置或模型任务通过验收。

Auto 要求个人账号与可用的系统沙箱。Linux 需要允许相应命名空间；Codex 自身沙箱可能拦截 `unshare`，应区分执行工具的限制与实际主机状态。不通过修改内核或 AppArmor 全局策略来让检查通过。

验收还必须核对**启动环境的 AppArmor 标签**。2026-11-26 的后续排查发现，Codex 启动的进程继承 `chatgpt (unconfined)`，而用户普通终端中的 agy 为 `unconfined`。前者的小任务通过，不能证明后者支持 Auto。用户会话日志明确记录了 `Terminal sandbox unavailable: AppArmor restricts unprivileged user namespaces`，随后 `auto mode is unavailable because the terminal sandbox is unavailable, falling back to default`。遇到这些记录时，应判定该会话的 Auto 未生效，不能仅凭配置值或其他环境中的 `unshare` 成功判定通过。

Ubuntu 24.04 的[官方发行说明](https://documentation.ubuntu.com/release-notes/24.04/#unprivileged-user-namespace-restrictions)提供了按应用授予 `userns` 的方法。模板见 [`modules/antigravity-manager/platforms/ubuntu/apparmor.profile.in`](../modules/antigravity-manager/platforms/ubuntu/apparmor.profile.in)。`sandbox-plan` 根据已核对的绝对二进制路径生成候选，并通过 `apparmor_parser --skip-kernel-load --skip-read-cache --skip-cache` 检查；不会加载策略。它涉及 `/etc/apparmor.d/` 的系统策略，须单独明确授权，普通 `configure` 不会启用。`flags=(unconfined)` 保留程序原有文件访问范围，并允许该程序及后代使用命名空间；同路径的未来替换程序会继承该授权，不能把它描述为严格文件系统隔离。

```bash
./swkit antigravity sandbox-plan
# 单独授权系统策略变更后执行；仅安装和加载专用规则时逐命令 sudo。
./swkit antigravity enable-sandbox
# 恢复时只卸载、删除仍匹配模板的专用规则，不处理其他 AppArmor 文件。
./swkit antigravity disable-sandbox
```

两个变更动作会生成私有 HTML/JSON 报告和规则快照，支持测试使用 `--no-open`。目标文件已有不同内容或是软链时拒绝覆盖和移除。仅重载该规则，不重启 AppArmor 服务；不修改全局 sysctl 或 agy 用户设置。

给该二进制加载专用规则后，应从普通终端重开 agy，确认实际标签、日志不再回退，再通过会话级设置临时排除 `always-proceed`，验证一个原白名单之外的无害命令。已有进程不会仅因加载规则而自动切换标签。针对旧会话的提示，也应读取其启动日志中的 `toolPermission=`；不能用之后改写的全局设置倒推旧会话的实际策略。

同日修复实测环境：Ubuntu 24.04.5 LTS、x86_64、`6.17.0-1033-oem`、agy `1.5.18`。使用 `aa-exec -i -p unconfined -- agy` 先进入普通终端的安全上下文，再由二进制路径匹配新规则；进程标签为 `ubuntu-setup-agy (unconfined)`，界面显示 Auto，启动日志没有沙箱不可用或回退记录。临时使用 `proceed-in-sandbox` 完成一次编辑和旧白名单之外的 Python 断言，输出 `AGY_AUTO_APPARMOR_OK`、退出码 `0`，没有人工工具确认；用户、挂载和进程命名空间均不同于宿主。全局 `kernel.apparmor_restrict_unprivileged_userns=1` 保持不变，系统修复前后的用户配置摘要相同。此结果不代表旧进程热更新、所有实际项目、联网或高风险操作均已验证；恢复命令未在本机卸载实测。

配置前先在当前版本中检查候选值，可用 `agy --settings /absolute/recommended.json` 临时覆盖，确认 `/config` 与状态栏显示 `auto`。该参数仅影响本次会话，不用于写入持久配置。正式配置后重新运行不带覆盖参数的 `agy`，在隔离目录内检查读文件、一次小编辑和一个测试命令，确认实际执行及授权表现。

脚本只检查 JSON、文件属性和 CLI 版本；不自动调用模型。配置成功不能替代原生加载、沙箱、自动审批、MCP 连通性和任务质量验证。CLI 在启动或保存时可能移除显式写出的默认值。脚本将缺省的 `agentMode` 视为“支持条件满足时使用 Auto”，避免反复补写 CLI 自动移除的默认值；它不证明 Auto 已在当前环境生效，仍须检查 `/config` 的实际值。

## 备份与恢复

修改前保存完整内容、属主和权限，使用同目录临时文件替换配置。已有软链、非本人文件、无效 JSON 或准备期间发生变化的文件不覆盖。配置匹配时不重写目标文件。

每次 `configure` 或 `restore` 在配置目录旁的 `ubuntu-setup-runs/` 下创建独立的私有运行目录，内含 before 和 after 快照、清单及 HTML/JSON 报告。默认请求打开报告，测试时使用 `--no-open`。快照可能包含私人配置，不进入 Git。

用 `./swkit antigravity restore --backup /绝对路径/本次运行目录` 回退新版 configure。使用非默认文件时还需传原 `--settings-file`。发现后续修改或权限变化就停止，保留原件并按字段合并。旧版 `settings.before.json` 和 `settings.after.json` 继续手工对比恢复。再次打开 agy 核对实际模式。

## 开发检查

```bash
bash -n scripts/antigravity.sh
shellcheck -x --source-path=SCRIPTDIR scripts/antigravity.sh
./swkit antigravity meta
./swkit antigravity help
./swkit antigravity status
```

`plan/configure --settings-file /absolute/path/settings.json` 可在临时目录演练合并、重复执行和异常输入，不改变 `agy` 自己加载的配置路径。开发测试不使用真实项目的凭据或配置。
