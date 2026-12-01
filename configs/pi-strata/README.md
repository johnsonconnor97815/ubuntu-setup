# Pi 连接 Strata 桌面版

`models.json` 是不含密钥的配置模板。它对应本机已验证的 Pi 1.2.0、Strata 桌面版 0.2.22 及其引擎 0.1.69，连接 `127.0.0.1:8080/v1`，使用桌面版的 `app-1` profile。

Strata 桌面版每次加载原生模型时会生成实例密钥。模板通过 Pi 支持的 `!command` 在请求时读取 `~/.config/strata/profiles/app-1.json` 指向的实例配置中的 `api_key`；密钥不会写进模板。需要 Python 3。profile 或实例文件不存在时返回占位值 `strata`；这不能启动服务或绕过服务认证。

配置时先备份 `~/.pi/agent/models.json`，只合并本次需要的 `providers.strata` 字段，保留其他 provider。不要用此文件覆盖整份现有配置。模型名称、端口、上下文大小和 profile 必须与实际服务核对。已有同名 provider 时，本次修复只更改了 `providers.strata.apiKey`。

修改后，在已打开的 Pi 窗口输入 `/model`，重新选择本地模型以加载配置。新启动的 Pi 进程直接读取新配置。实测覆盖默认 `xhigh` 思考级别的无工具消息；第三方扩展、工具调用、其他 profile、卸载重载和开机启动不在本次验证范围内。

校验模板：

```sh
python3 -m json.tool configs/pi-strata/models.json > /dev/null
git diff --check
```

配置依据：[Pi v1.2.0 模型配置](https://github.com/earendil-works/pi/blob/v1.2.0/packages/coding-agent/docs/models.md)。实例密钥的生成方式另外核对了本机 Strata 0.2.22 的 `host/server/native-control.mjs`。
