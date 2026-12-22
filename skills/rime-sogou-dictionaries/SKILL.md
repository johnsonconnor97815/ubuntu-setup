---
name: rime-sogou-dictionaries
description: 为 Ubuntu Fcitx5 自动配置白霜拼音、添加搜狗「网络流行新词」和「开发大神专用词库」，并部署每日热词更新。用于方案迁移、词库去重、隔离试编译和桌面验收。
---

# 为白霜拼音补充搜狗词库

用户要求配置本 Skill 时，由 Agent 完成方案切换（如有需要）、两份词库部署、每日热词更新和验收。复用已验证的配置和工具；发现已部署的阶段时，核对状态后继续。用户明确要求预览、一次性配置或自定义时间时，以其要求为准。

1. 核对目标桌面 Fcitx5 的当前 RIME 方案、用户目录和编译配置中的 `translator/dictionary` 与 `translator/user_dict`。默认目录是 `${XDG_DATA_HOME:-$HOME/.local/share}/fcitx5/rime`。检查 Python 3.10+、PyYAML、`curl` 和 Ubuntu 的 `librime-bin`。缺少依赖时，先模拟安装，核对实际依赖变更及 `librime-bin` 与当前 librime 的版本，再补齐。白霜已在用时，核对两份补充表及来源摘要，按需更新；其他方案按下节准备迁移，再在同一隔离目录生成和试编译搜狗补充表。安装输入法框架属于单独的操作。
2. 从[网络流行新词](https://pinyin.sogou.com/dict/detail/index/4)和[开发大神专用词库](https://pinyin.sogou.com/dict/detail/index/75228)的官方下载按钮分别获取两份 `.scel`。使用实际下载文件的词条数和摘要记录来源。可在私有临时目录准备个人词库文本导出。使用 `rime_dict_manager -b <用户词库名>` 时，在稳定复制的用户词库上运行，避免触碰桌面正在使用的数据库或同步目录。
3. 用 Python 3.10+ 和 PyYAML 准备候选文件。脚本读取指定的 RIME 目录，输出到一个尚不存在、位于该目录之外的私有目录。个人词库导出可选，提供后也参与去重。

   ```sh
   python3 skills/rime-sogou-dictionaries/scripts/prepare.py \
     --rime-dir "${XDG_DATA_HOME:-$HOME/.local/share}/fcitx5/rime" \
     --hotwords "$stage/hotwords.scel" --developer "$stage/developer.scel" \
     --output "$stage/prepared"
   ```

   按需追加 `--personal-export "$stage/rime_frost.userdb.txt"`。检查输出的 `report.json`，核对原始、重复、跳过和新增数量。保留两份独立的补充表。RIME 1.10 的 `import_tables` 不递归，汇总词库必须保留白霜主词库的直接导入列表和本地词条。更新白霜之后重新生成汇总词库。用户要单独关闭其中一份时，移除汇总词库里的对应导入即可。
4. 在独立的 RIME 用户目录试部署。复制当前配置、词库和模型，省略 `installation.yaml` 和同步目录，再覆盖候选目录生成的 YAML。可用 `rime_deployer --build "$trial_rime_dir" /usr/share/rime-data` 编译。核对编译使用原个人词库名和原有模糊音、模型设置，并检查新老词库都被收录。用每份新增词表中的一个代表词，再加几组原常用词、整句和模糊音，对比修改前后的首选及前五。出现明显退步时先修正并复测。
5. 应用前备份当前 `rime_frost.custom.yaml` 和同名扩展词库，核对从准备到应用期间用户配置没有变化。先放入词库，再原子替换补丁。保留其他补丁键和 `*.userdb`。通过 Fcitx5 的 RIME 菜单选择「重新部署」，也可在目标桌面的用户 D-Bus 会话调用同一入口：

   ```sh
   busctl --user call org.fcitx.Fcitx5 /controller org.fcitx.Fcitx.Controller1 \
     SetConfig sv fcitx://config/addon/rime/deploy 'a{sv}' 0
   ```

6. 等待部署完成后检查生效的编译配置和桌面实际候选。部署后若不能正常输入或旧词库绑定发生变化，先恢复已备份的补丁及本次替换的词库，再重新部署并复查。词库验证通过后立即部署下文的定时服务。交付时报告两份词库各自的新增数量、验证结果、下次触发时间和备份位置。原始下载、个人词库和运行记录保存在目标机器的私有目录。

## 从已有方案切换到白霜

1. 从[白霜官方发布页](https://github.com/gaboolic/rime-frost/releases)选择与目标 librime 匹配的版本，下载 `rime-frost-schemas.zip`，记录发布版本和校验结果。核对方案所需的 Lua 插件、整句模型及其文件。Ubuntu 缺少插件时先用 APT 模拟安装 `librime-plugin-lua` 和 `librime-plugin-octagram`，确认与已安装的 librime 匹配，再安装实际缺少的插件。
2. 复制现有 RIME 配置到私有试部署目录，检查白霜方案及其引用的词表、Lua、OpenCC、整句模型和辅助码。将内容不同的同名资源放到独立路径，并更新白霜引用。例如雾凇和白霜都使用 `cn_dicts/`，可将白霜的直接导入改成 `frost_cn_dicts/`。保留现有全局配置、自定义短语、旧方案和个人词库，避免整包覆盖。使用在目标 librime 上已验证兼容的共享资源。
3. 检查旧方案的模糊音、个人词库和全局设置。确认两个方案的个人词库编码兼容后，在白霜补丁中显式绑定原 `translator/user_dict`（全拼雾凇通常是 `rime_ice`），并在临时副本上验证。将兼容的模糊音补丁迁入白霜。将 `rime_frost` 置于生效的 `schema_list` 首位，保留其他方案和全局补丁。若 `default.custom.yaml` 由配置工具生成，先核对它与 `default.yaml` 的覆盖关系，再改实际控制方案列表的文件。
4. 按上文先试编译白霜和两份词库，再比较白霜加词前后及旧方案的候选。检查编译结果中的整句模型、模糊音、个人词库绑定和辅助码。备份将要修改的文件并保存新增文件清单，核对实际目录仍与试部署前一致。先写新增资源和补丁，最后更新方案列表并通过 Fcitx5 重新部署。
5. 部署完成后通过 RIME 菜单选择白霜。如果目标桌面的 `/rime` 提供 `org.fcitx.Fcitx.Rime1`，在有活动 RIME 输入上下文时调用 `busctl --user call org.fcitx.Fcitx5 /rime org.fcitx.Fcitx.Rime1 SetSchema s rime_frost`。用 `GetCurrentSchema` 和新建输入上下文核对当前方案及选中状态是否保存。检查桌面实际候选中的新增词、常用词、整句和模糊音。如果插件已装好但桌面进程还未加载，用目标桌面的重启入口重新加载再验证。需要回退时恢复方案列表及已备份的配置，按清单处理本次新增文件，重新部署并切回旧方案。

## 单独更新网络流行新词

已应用本 Skill 的两份词库时，可运行 `scripts/update_hotwords.py`。它使用 Ubuntu `librime-bin` 提供的 `rime_deployer`、`rime_dict_manager` 和 `rime_table_decompiler`。定时服务使用 Ubuntu 软件包安装到 `/usr/bin` 的工具。手动运行也可指定兼容的工具目录，或沿用默认的 `${XDG_STATE_HOME:-$HOME/.local/state}/ubuntu-setup/rime-hotwords/tools`。

```sh
python3 skills/rime-sogou-dictionaries/scripts/update_hotwords.py --tools-dir /usr/bin --verify-only
python3 skills/rime-sogou-dictionaries/scripts/update_hotwords.py --tools-dir /usr/bin
```

预览也会下载、去重、试编译并逐条核对候选词是否进入编译结果。可加 `--source /path/to/hotwords.scel` 预览指定文件。正常运行遇到相同的下载摘要即跳过。新版本在隔离目录验证后才原子替换热词文件，随后让 Fcitx5 重新部署并读回编译产物。失败时恢复上一版热词。运行中断时，下次运行先处理未完成的回退记录。个人词库仅从临时副本导出参与去重。

## 部署本机 systemd 定时更新

1. 核对目标用户的 systemd 会话能连接桌面 Fcitx5，确认白霜的汇总词库已启用网络流行新词，且 `/usr/bin` 下的三个 RIME 工具都可用。
2. 核对用户服务管理器的状态目录和单元搜索路径。将 `scripts/prepare.py` 和 `scripts/update_hotwords.py` 安装到用户状态目录下的 `ubuntu-setup/rime-hotwords/scripts/`，将 [systemd 单元](assets/systemd) 安装到 `${XDG_CONFIG_HOME:-$HOME/.config}/systemd/user/`。用户状态目录通常为 `${XDG_STATE_HOME:-$HOME/.local/state}`，必须与服务中的 `%S` 一致。比较目标文件后再替换，保留原有配置备份和更新记录。已有其他热词定时任务时，确认其用途后再切换，避免重复运行。
3. 用部署后的脚本执行 `--tools-dir /usr/bin --verify-only`，核对隔离编译结果。用 `systemd-analyze --user verify` 校验两个单元，再按下列顺序重载、手动运行服务和启用定时器。手动运行应成功更新或报告 `unchanged`，失败时先排查和复测。

   ```sh
   systemctl --user daemon-reload
   systemctl --user start rime-hotwords-update.service
   journalctl --user -u rime-hotwords-update.service -n 10
   systemctl --user enable --now rime-hotwords-update.timer
   systemctl --user list-timers rime-hotwords-update.timer
   ```

4. 查读定时器的启用、等待状态和下次触发时间。默认按本机时间每天 04:30 检查「网络流行新词」，定时器停用期间错过触发会在重新启动后补跑一次。发现新版时自动去重、试编译并部署；桌面 Fcitx5 不可用时保留当前词库，下次触发再试。开发大神专用词库在首次配置和手动维护时更新。暂停每日更新可运行 `systemctl --user disable --now rime-hotwords-update.timer`。
