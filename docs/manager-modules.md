# Codex 与 Pi 管理子模块

从 `ubuntu-setup` 根目录启动 Codex，仍可直接调用 `codex-manager`、`pi-manager` 和配套 Skill。两个模块可以单独安装或升级。本文中的安装只涉及 Git 检出，不配置本机客户端。

| 子模块 | 内容 | 父仓保留的部分 |
| --- | --- | --- |
| [codex-manager](../modules/codex-manager/README.md) | Codex CLI 与桌面版管理、个人配置同步、查证与回复、终端、Codex 和 Claude Code 共用的证据规则 | Codex 与 tmux 安装器、Ubuntu 查证脚本、`swkit`、`configs/codex-routing/` |
| [pi-manager](../modules/pi-manager/README.md) | Pi CLI、Pi Desktop 管理、配置方案、Linux 重置工具和 `pi-reset` Skill | `./pi-reset` 转发入口、Linux 桌面安装器、Strata 模板 |

Ubuntu 检查、安装、更新评审、RIME、Zsh 和依赖 Ubuntu 脚本的 Claude 扩展管理仍由父仓维护。两个管理模块不会自动安装到用户全局目录。保存个人配置的仓库与这两个源码仓库分开，不能用模块的 origin 作为个人配置来源。

## 首次检出和更新

父仓公开，两个模块均为私有。只需要 Ubuntu 基础功能时可普通克隆，无需初始化。执行下面命令的账号须能读取对应私库。在父仓库根运行，可省略不需要的路径。

```sh
git submodule update --init -- modules/codex-manager modules/pi-manager
git submodule status
```

更新父仓后也用同一命令检出父仓锁定的版本。若模块有未提交改动，先在子模块内检查工作区并保护改动，不使用强制检出。缺访问权限时，保留当前版本，先核对本机 Git 登录和私库授权。公开发布父仓变更时，模块名称、仓库地址、提交号和入口说明对外可见，私库内容仍需授权。

初始化后重新在父项目打开会话。可分别要求「让 codex-manager 只校验仓库的字段方案」和「让 pi-manager 只校验 Pi 方案，不操作本机」。主会话遵循[委派规则](../AGENTS.md#管理-agent-和-skill)，角色入口要求先读对应模块的完整指令。Ubuntu 专用命令从父仓根调用，模块内相对命令从对应子模块根执行。父仓根的只读验证示例为

```sh
python3 -B modules/codex-manager/configs/codex-manager/sync.py check
python3 -B modules/pi-manager/configs/pi-manager/check.py
python3 -B -m unittest discover -s tests -p test_manager_modules.py -v
```

最后一项在临时用户目录核对入口、缺模块时的提示和项目内外发现范围。没检出模块时跳过相应命令测试，缺少 Codex 时跳过发现检查。子模块自身的隔离回归见各自 README。检查结果不能代替实际安装或登录后的行为。

## 其他父项目

在 Mac 或 Windows 项目中可只添加一个模块。以 Git 仓库根为工作目录，按需执行下列命令。

```sh
git submodule add https://github.com/johnsonconnor97815/codex-manager.git modules/codex-manager
git submodule add https://github.com/johnsonconnor97815/pi-manager.git modules/pi-manager
```

1. 将选中模块的 `host/` 中的普通文件按相对路径合入父仓，包含隐藏目录 `.codex/agents/`、`.agents/skills/` 和 `.claude/skills/`。若有同名入口，先核对差异，不覆盖已有定制。仅添加 Git 子模块不会在父项目根自动注册这些入口。
2. 将模块 README 中的主会话委派规则合入父仓的 `AGENTS.md`。保留项目原有规则。无需复制 Ubuntu 的系统脚本、全局配置或用户数据。
3. 将父仓入口、`.gitmodules` 和子模块指针一起版本管理。在父仓新开会话复核实际发现和只读命令。入口不依赖软链，Linux、macOS 和原生 Windows 的执行能力仍需分开验证。

**平台限制**。两个仓库提供普通文件入口与方案校验。Codex 的完整 GitHub 同步及派工验收和 Pi 清空工具目前依赖 Linux。macOS 的 Pi Desktop 方案须指定已核实目录。原生 Windows 不执行依赖 Unix 属主和文件权限的配置写入。各平台的 CLI 安装和桌面操作须根据宿主与目标版本核实。

## 独立升级与回退

先检查 `git -C modules/codex-manager status --short --branch` 和父仓的 `git diff --submodule=log`。修改逻辑和配置方案时在模块的开发分支完成审查与测试，先发布子仓提交。父仓获取该提交后，复核 `host/` 与父仓入口差异，在父仓执行回归，再记录新指针。Pi 的步骤相同，可以独立选择版本。

回退时先保护本地修改，恢复父仓上一个兼容的模块指针和配套入口，再按上文的 `git submodule update` 检出锁定版本。Git 回退不会还原已写入的个人配置，也不能恢复被重置的数据。
