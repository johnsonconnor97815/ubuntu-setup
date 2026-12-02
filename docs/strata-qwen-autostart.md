# Strata 本地 Qwen 开机自启

本文档保存可复用的 systemd 用户级服务模板与运维流程，用于在重装或换机后恢复本地 Qwen 推理服务（通过 `strata serve` 常驻监听本地端口）的开机自启。它不自动安装 Strata、NVIDIA 驱动或模型权重，也尚未接入 `swkit` 通用软件管理。

## 适用条件与范围

- 目标环境为 Ubuntu（本机参考：`systemd 255`），已安装 Strata Terminal（本机参考版本 `0.1.69`，入口为 `~/.local/bin/strata`）及目标模型运行配置（profile JSON）。
- 本机需具备可用的 NVIDIA GPU 与驱动（服务启动前通过 `nvidia-smi --query-gpu=index --format=csv,noheader` 检查）。
- 若模型权重放在独立挂载盘上，需确保该挂载点在 `/etc/fstab` 或对应挂载单元中配置正确（`ExecStartPre` 通过 `mountpoint -q` 检查挂载状态）。
- 服务仅监听回环地址（默认 `127.0.0.1:8080`），不暴露到局域网或公网。

## 模板与占位符说明

服务模板位于 [configs/strata-qwen/strata-qwen.service.in](../configs/strata-qwen/strata-qwen.service.in)。单元内路径使用 systemd 用户目录占位符 `%h`，避免在仓库中硬编码开发机用户名或绝对家目录。

| 占位符 | 含义 | 本机参考值 |
| --- | --- | --- |
| `@DESCRIPTION@` | systemd 服务描述 | `Strata local Qwen inference (rSalone IQ3_S)` |
| `@BACKING_MOUNT@` | 权重所在数据盘挂载点 | `%h/aosp` |
| `@STRATA_PROFILE@` | Strata 模型运行配置路径 | `%h/.local/share/strata/install/strata-rsalone-l6-41-iq3_s.json` |
| `@HOST@` | 服务监听地址 | `127.0.0.1` |
| `@PORT@` | 服务监听端口 | `8080` |

如果目标机器的模型权重直接位于系统盘家目录（未单独挂载数据盘），请根据实际情况调整或移除 `ExecStartPre=/usr/bin/mountpoint -q ...` 这一行。

## 部署与启用步骤

1. **检查前置条件**：确认 Strata 入口、目标 profile JSON、权重挂载点与 GPU 均就绪，并查看用户 linger 状态：

   ```bash
   ls -l ~/.local/bin/strata ~/.local/share/strata/install/strata-rsalone-l6-41-iq3_s.json
   mountpoint -q ~/aosp
   nvidia-smi --query-gpu=index --format=csv,noheader
   loginctl show-user "$USER" -p Linger
   ```

2. **备份已有服务文件**：如果 `~/.config/systemd/user/strata-qwen.service` 已存在，先检查其中是否有非本模板引入的定制内容，并备份到用户私有状态目录（保留属主与权限，不提交到仓库）：

   ```bash
   mkdir -p ~/.local/state/ubuntu-setup/backups/strata-qwen
   if [[ -e ~/.config/systemd/user/strata-qwen.service ]]; then
     cp -p ~/.config/systemd/user/strata-qwen.service \
       ~/.local/state/ubuntu-setup/backups/strata-qwen/strata-qwen.service."$(date +%Y%m%d-%H%M%S)".bak
   fi
   ```

3. **渲染候选文件并校验语法**：将占位符替换为目标机实际值生成 `/tmp/strata-qwen.service`（保持 `.service` 文件名以便 `systemd-analyze` 解析），校验无报错或警告后再安装：

   ```bash
   python3 - <<'PY'
   from pathlib import Path

   tpl = Path("configs/strata-qwen/strata-qwen.service.in").read_text(encoding="utf-8")
   rendered = (
       tpl.replace("@DESCRIPTION@", "Strata local Qwen inference (rSalone IQ3_S)")
       .replace("@BACKING_MOUNT@", "%h/aosp")
       .replace("@STRATA_PROFILE@", "%h/.local/share/strata/install/strata-rsalone-l6-41-iq3_s.json")
       .replace("@HOST@", "127.0.0.1")
       .replace("@PORT@", "8080")
   )
   Path("/tmp/strata-qwen.service").write_text(rendered, encoding="utf-8")
   PY

   systemd-analyze --user verify /tmp/strata-qwen.service
   mkdir -p ~/.config/systemd/user
   install -m 0644 /tmp/strata-qwen.service ~/.config/systemd/user/strata-qwen.service
   rm -f /tmp/strata-qwen.service
   ```

4. **重载并启用开机自启**：

   ```bash
   systemctl --user daemon-reload
   systemctl --user enable --now strata-qwen.service
   ```

   如果希望机器开机后无需登录桌面就拉起该用户服务，且第 1 步中 `Linger` 为 `no`，需额外执行：

   ```bash
   loginctl enable-linger "$USER"
   ```

## 调度降权与资源互斥说明

- **调度降权**：模板设置了 `Nice=5`、`IOSchedulingClass=best-effort` 与 `IOSchedulingPriority=6`，用于减轻开机冷启动读取大型模型权重时对桌面交互和前台进程的 CPU / 磁盘 I/O 抢占。它们**不会减少内存或显存占用**，也不会改变 `RLIMIT_MEMLOCK` 限制。
- **冷启动耗时**：本机实测 `rsalone-qwen3.8-flash-next-l6-41-iq3_s` 从服务启动到 HTTP 端口就绪约需 3–4 分钟；加载过程中引擎日志会提示桌面可能短时卡顿。
- **端口与显存互斥**：本机实测模型就绪后，NVIDIA GeForce RTX 4090 D（`24564 MiB`）显存占用约 `23362 MiB`、剩余约 `697 MiB`，并占用 `127.0.0.1:8080`。需要切换到 Strata 桌面版加载其他模型、启动 `deepseek-local.service` 或运行其他高显存任务前，请先停止本服务：

  ```bash
  systemctl --user stop strata-qwen.service
  ```

- **与 Pi / Strata 桌面版配置的区别**：[configs/pi-strata/models.json](../configs/pi-strata/models.json) 通过 `!command` 读取 Strata 桌面版 `app-1` profile 生成的动态 `api_key`；而本服务直接运行 CLI `strata serve` 监听 `http://127.0.0.1:8080/v1`，不依赖桌面版 `app-1` 动态密钥文件。

## 日常启停、日志与验证方法

常用运维命令：

```bash
systemctl --user status strata-qwen.service --no-pager -l
systemctl --user stop strata-qwen.service
systemctl --user start strata-qwen.service
systemctl --user restart strata-qwen.service
journalctl --user -u strata-qwen.service -f
```

验证分层（配置校验、接口存活与实际重启验收需分开报告）：

1. **配置与调度参数检查**：

   ```bash
   systemd-analyze --user verify ~/.config/systemd/user/strata-qwen.service
   systemctl --user show strata-qwen.service \
     -p Nice -p IOSchedulingClass -p IOSchedulingPriority -p UnitFileState -p ActiveState -p SubState
   systemctl --user is-enabled strata-qwen.service
   ```

   注：`systemctl --user show` 中 `IOSchedulingClass=2` 对应 `best-effort`。修改已运行服务的单元配置并 `daemon-reload` 后，新的 `Nice` 与 I/O 调度设置将在下次重启该服务或重启系统后对进程生效。

2. **进程级调度验证**：服务重启或开机后，可核对实际运行中 `strata` 进程的 nice 与 ionice（替换 `<PID>` 为服务 `MainPID`）：

   ```bash
   ps -o pid,nice,comm -p <PID>
   ionice -p <PID>
   ```

3. **端口与接口存活检查**：

   ```bash
   ss -tlnp sport = :8080
   curl -sS -w "\nHTTP %{http_code}\n" http://127.0.0.1:8080/v1/models
   ```

4. **实际推理与真实重启验收**：`/v1/models` 返回 `HTTP 200` 仅证明模型加载完成且服务端口可访问，不代替实际推理请求；开机全链路自启（含挂载盘与 NVIDIA 驱动就绪时序）仍需在目标机执行真实重启后确认。

## 关闭自启与恢复限制

- **改为开机后按需手动启动**：

  ```bash
  systemctl --user disable strata-qwen.service
  ```

  禁用后仍可随时通过 `systemctl --user start strata-qwen.service` 手动拉起。

- **恢复旧服务文件**：先比较当前 `~/.config/systemd/user/strata-qwen.service` 与私有备份的差异，确认未混入其他后续人工修改后，再复制还原并执行 `systemctl --user daemon-reload`（若服务正在运行且需应用旧配置，再手动 `restart`）。
- **边界限制**：本流程不自动删除已下载的模型权重，也不自动修改用户的 `Linger` 设置。
