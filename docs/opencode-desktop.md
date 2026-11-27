# OpenCode 桌面版

`scripts/opencode-desktop.sh` 管理 Ubuntu/Debian 上原生架构的 `opencode` 桌面软件包，使用共享 APT 函数。它接受已经下载的官方 `.deb` 和对应发布资产的 SHA-256，不负责选择版本或下载。`status` 只读取包状态，不启动界面；命令行版的版本与桌面包版本分别检查。

从 [OpenCode 官方下载页](https://opencode.ai/desktop) 获取本机架构的 `.deb`，在[对应 GitHub 发布页](https://github.com/anomalyco/opencode/releases)读取同名资产的 SHA-256。核对官网实际指向的版本，不能只依据 GitHub 的 `latest`：2026-11-26 核对时官网桌面下载为 `2.4.2`，GitHub `releases/latest` 仍返回 `1.19.6`。

```bash
./swkit opencode-desktop status
./swkit opencode-desktop plan /absolute/path/opencode.deb <published-sha256>
./swkit opencode-desktop update /absolute/path/opencode.deb <published-sha256>
```

`install` 使用相同的包文件与校验值，已安装时跳过。`plan` 使用缓存索引，不提权、不刷新索引、不安装软件。执行先检查当前计划，需要变更时刷新索引并重新核对文件和依赖；拒绝降级、其他软件的安装或升级、以及连带删除。出现依赖变更时需另行评估，不自动扩大安装范围。安装通过 `apt_install --no-remove` 执行，仅为所需包管理命令提权。`remove` 保留用户配置和数据，拒绝连带删除其他软件。

升级前退出桌面程序，备份其用户配置、状态和会话数据；SQLite 数据库应在程序退出后复制，或使用 SQLite 备份接口。常见路径包括 `~/.config/ai.opencode.desktop`、`~/.config/opencode`、`~/.local/share/opencode`，实际路径须在目标机器核对。备份可能含登录凭证，保存在用户私有目录，不提交到仓库。

从 1.x 到 2.x 的配置与插件兼容性须按[官方迁移说明](https://opencode.ai/docs/migrate-v1/)核对：V1 插件需要迁移，服务接口也有变化。保留旧版本安装包及升级前数据；软件包降级与数据库格式恢复是两件事，本脚本不提供自动回滚。恢复时先退出程序并核对备份后的新数据，不能直接覆盖后续产生的会话。

完成安装后重新读取包版本，重启桌面程序，核对窗口与启动日志，再按实际用途验证模型、会话、插件及远端连接。包安装成功不能代表这些功能已验证。

开发检查：

```bash
bash -n scripts/opencode-desktop.sh test/opencode_desktop_test.sh
shellcheck -x --source-path=SCRIPTDIR scripts/opencode-desktop.sh test/opencode_desktop_test.sh
bash test/opencode_desktop_test.sh
```

离线测试覆盖校验值错误、架构或包名不符、降级、依赖计划变化、失败传播和重复执行，不执行真实安装。机器实况、升级日志和备份留在目标机器，不随代码发布。
