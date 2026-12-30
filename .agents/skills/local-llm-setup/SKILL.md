---
name: local-llm-setup
description: 跨平台（macOS、Linux、Windows）探测硬件容量边界，由宿主 Agent 大模型结合联网搜索与公开模型仓库实时检索（HuggingFace / Ollama）动态推荐最新本地大模型与运行时，按预览优先原则执行装机验算、安装、服务配置、模型验收、合成测速及本地编程 Agent 对接。清理缓存或重置使用 local-llm-reset。
---

从项目根读取 modules/local-llm-manager/skills/local-llm-setup/SKILL.md 的完整指令，命令以 modules/local-llm-manager/ 为工作目录。若未检出，只提示在父仓运行 git submodule update --init -- modules/local-llm-manager，不使用同名全局副本。
