# Strata 0.2.22 自定义模型的原生加载修复

本地补丁解决管理页发现自定义 `strata-*.json` 配置、但“使用版本”被禁用的问题。它不是 Strata 通用安装器，也没有修改模型目录或把自定义权重声明为内置版本。

## 适用范围与行为

- 上游：`Niko1221/Strata`，标签 `v0.2.22`，提交 `b28ca95e3e6847f2d5e317994f253b66716deeaa`。
- [源码补丁](../patches/strata/v0.2.22-custom-native-models.patch)包含两个前端文件及一个行为测试文件。
- 管理页中，没有内置目录条目、但已有完整运行配置的模型显示可用的“使用版本”。它调用现有 `/api/native/operations` 的 `load` 操作，传入实际配置 ID，不调用安装或准备流程。
- 加载中禁用重复操作，显示进度、取消和失败信息。加载完成后可“在聊天中使用”，也可卸载后再加载。切换聊天时清除先前选中的 API 模型。
- 已有内置版本继续走原来的版本选择流程；文件缺失、退役模型和其他正在执行的原生操作不因此获得加载许可。后端仍检查配置和运行条件。

补丁只增加前端入口。配置检查、显存分配、引擎身份验证、运行实例所有权和聊天路由沿用当前版本后端。未绕过权重校验，未修改引擎或控制组件。

## 构建与检查

准备该上游提交的源码，使用 Node 24.12+ 和 npm。`UBUNTU_SETUP_ROOT`、`STRATA_SRC` 均由执行者设为本机实际仓库路径；不要覆盖有其他改动的源码。

```sh
git -C "$STRATA_SRC" rev-parse HEAD
git -C "$STRATA_SRC" apply --check "$UBUNTU_SETUP_ROOT/patches/strata/v0.2.22-custom-native-models.patch"
git -C "$STRATA_SRC" apply "$UBUNTU_SETUP_ROOT/patches/strata/v0.2.22-custom-native-models.patch"
cd "$STRATA_SRC/app/host"
npm ci --ignore-scripts --no-audit --no-fund
node node_modules/typescript/bin/tsc --noEmit
node tests/custom-native-model.test.mjs
node node_modules/vite/bin/vite.js build
```

`custom-native-model.test.mjs` 执行真实组件的按钮处理函数；只替换主机状态和外部效果。覆盖完整配置可加载、缺失文件或其他任务时禁用、加载中取消、选择原生聊天、卸载后重新加载及错误显示。模型加载是否成功还必须实机验收。

构建遵循[上游 0.2.22 构建清单](https://github.com/Niko1221/Strata/blob/v0.2.22/app/host/package.json)。Context7 没有该版本专属索引时，不能以当前分支文档代替目标源码。

## 部署及恢复

1. 保留已校验的官方 AppImage。复制其完整解包目录为独立的本地修复目录，复制必须保留权限和软链，不使用可修改原文件的硬链接。
2. 仅替换副本中 `usr/lib/Strata/host/dist` 为上述构建结果。保留原生桌面外壳、Node、控制组件和引擎。
3. 保存当前 `.desktop` 启动入口及应用、模型配置。将启动入口的 `Exec` 和 `TryExec` 指向修复副本的 `AppRun`。这是用户级改动，无需 root。
4. 先保存聊天草稿，再通过官方 `AppRun --quit` 正常退出。已有 CLI 模型必须按实际 owner/instance ID 正常停止；不得直接启动第二个占用同一 GPU 的引擎。
5. 在客户端保存所需的模型服务端口；8080 是本次目标，不能假定其他机器也使用该端口。启动修复版后在管理页加载。

本次目标副本位于 `~/.local/opt/strata/0.2.22-custom-native-models/AppDir`；模型、会话和配置仍在原目录。机器实况、备份和验收报告保存在用户私有状态目录，不提交到仓库。

恢复时正常退出修复版，检查启动入口是否有后续修改，再恢复备份的官方入口。若需恢复原 CLI 服务，先确认客户端已卸载模型和释放端口，再启动原有命名配置。不得直接用旧应用状态覆盖之后的新聊天。更新 Strata 后需检查上游是否已修复，并重新验证补丁适用性；不要把本地补丁无检查地套用到其他版本。

## 实机验收要求

从模型停止的状态开始，通过同一桌面客户端后台的界面点击原先灰色的按钮，并分别记录界面与原生独立窗口的验证范围。

- 按钮可点击，加载操作使用实际自定义配置 ID；没有重新下载或准备权重。
- 客户端拥有新运行实例，只有一个目标端口监听者。引擎读取原权重，关键上下文、KV、预填充和并发参数保持预期值。
- 选择原生实例聊天，检查会话路由不是之前的 API 连接，并获得实际回答。
- 在管理页卸载，再通过同一按钮加载，检查状态、端口和聊天功能。
- 独立窗口里能完成同样的操作；浏览器镜像不能单独证明这一项。

当前构建、类型检查及六项组件行为测试已通过。运行验收以本次私有 HTML/JSON 记录为准；构建成功不代表 GPU 加载验收完成。
