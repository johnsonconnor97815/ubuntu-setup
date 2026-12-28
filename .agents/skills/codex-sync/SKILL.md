---
name: codex-sync
description: 同步 Codex 配置时默认将本机偏好、指令、Agent 和 Skill 保存到本人 GitHub 私人仓库，支持在 Linux、macOS 和 Windows 恢复配置、安装插件和设置 Gemini 派工。也可只比较、按字段同步，或按“帮我恢复 Codex 个人配置”从指定仓库换机恢复。普通 Git 操作、上传会话或更新程序不适用。
---

从项目根目录读取 `modules/codex-manager/skills/codex-sync/SKILL.md` 中的完整流程，按正文执行。以 `modules/codex-manager/` 为模块工作目录。若缺少该文件，停止这项操作，提示在父仓库运行 git submodule update --init -- modules/codex-manager，不要初始化无关模块或改用其他副本。按照完整流程核实授权和平台，未读到正文时不要执行变更。
