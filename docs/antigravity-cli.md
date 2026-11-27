# Antigravity CLI 日常配置

用于已经安装并登录的 `agy`，减少常规开发中的权限打断和界面噪声。配置以[官方 CLI 最佳实践](https://antigravity.google/docs/cli/best-practices/)和[配置参考](https://antigravity.google/docs/cli/reference/)为依据，核对时间为 2026-11-26。不是第三方登录代理，也不改变订阅的计费方式。

## 预设与使用

预设只维护在 [`configs/antigravity/recommended.json`](../configs/antigravity/recommended.json)，通过 [`scripts/antigravity.sh`](../scripts/antigravity.sh)合并到当前用户的 `~/.gemini/antigravity-cli/settings.json`。机器上的唯一配置是合并后的文件，预设不包含账号、凭据、绝对项目路径或整份个人设置。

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

脚本需要已经安装的 `jq`、`agy 1.5.7+`（当前限定 `1.x`）以及已有配置文件，不安装或升级依赖。`status` 只检查 CLI 是否存在并显示版本，不表示配置或模型任务通过验收。

Auto 要求个人账号与可用的系统沙箱。Linux 需要允许相应命名空间；Codex 自身沙箱可能拦截 `unshare`，应区分执行工具的限制与实际主机状态。不通过修改内核或 AppArmor 全局策略来让检查通过。

配置前先在当前版本中检查候选值，可用 `agy --settings /absolute/recommended.json` 临时覆盖，确认 `/config` 与状态栏显示 `auto`。该参数仅影响本次会话，不用于写入持久配置。正式配置后重新运行不带覆盖参数的 `agy`，在隔离目录内检查读文件、一次小编辑和一个测试命令，确认实际执行及授权表现。

脚本只检查 JSON、文件属性和 CLI 版本；不自动调用模型。配置成功不能替代原生加载、沙箱、自动审批、MCP 连通性和任务质量验证。CLI 在启动或保存时可能移除显式写出的默认值。脚本将缺省的 `agentMode` 视为“支持条件满足时使用 Auto”，避免反复补写 CLI 自动移除的默认值；它不证明 Auto 已在当前环境生效，仍须检查 `/config` 的实际值。

## 备份与恢复

修改前保存完整内容、属主和权限，使用同目录临时文件替换配置。已有软链、非本人文件、无效 JSON 或准备期间发生变化的文件不覆盖。配置匹配时不重写目标文件。

每次 `configure` 在配置目录下的 `ubuntu-setup-runs/` 保存私有 HTML/JSON 报告和修改后快照；有修改时同时保存 `settings.before.json`。目录为 `0700`，快照保留原文件权限，不进入 Git。默认请求浏览器打开报告，自动测试可用 `--no-open`。

恢复前关闭自己的相关会话，比较当前配置与 `settings.after.json`。若之后没有其他改动，可使用 `settings.before.json` 恢复；若有后续修改，应仅撤销本次七个设置，保留模型、权限及其他新增内容。没有自动恢复命令。恢复后重新打开 `agy` 验证。

## 开发检查

```bash
bash -n scripts/antigravity.sh
shellcheck -x --source-path=SCRIPTDIR scripts/antigravity.sh
./swkit antigravity meta
./swkit antigravity help
./swkit antigravity status
```

`plan/configure --settings-file /absolute/path/settings.json` 可在临时目录演练合并、重复执行和异常输入，不改变 `agy` 自己加载的配置路径。开发测试不使用真实项目的凭据或配置。
