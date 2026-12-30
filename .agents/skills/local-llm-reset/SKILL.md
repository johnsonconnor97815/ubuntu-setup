---
name: local-llm-reset
description: 按预览优先与作用域隔离原则安全清理本地大模型受管配置或模型权重缓存（区分 config、cache 与 all），检查活跃端口与路径属主，避免误删多 GB 模型权重或中断运行中的推理服务。
---

从项目根读取 modules/local-llm-manager/skills/local-llm-reset/SKILL.md 的完整指令，命令以 modules/local-llm-manager/ 为工作目录。若未检出，只提示在父仓运行 git submodule update --init -- modules/local-llm-manager，不使用同名全局副本。
