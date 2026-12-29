---
name: codex-sync
description: 同步 Codex 配置，默认用 github_recovery.py 把受支持的偏好、指令、Agent、Skill 和绑定服务的静态密钥加密备份到 GitHub 私人仓库，或按要求换机恢复。也支持只比较、按字段处理和明确指定旧版快照。
---

从项目根目录读取 `modules/codex-manager/skills/codex-sync/SKILL.md` 中的完整流程，按正文执行。以 `modules/codex-manager/` 为模块工作目录。若缺少该文件，停止这项操作，提示在父仓库运行 git submodule update --init -- modules/codex-manager，不要初始化无关模块或改用其他副本。按照完整流程核实授权和平台，未读到正文时不要执行变更。
