# Robot

基于 NapCat 的 QQ 机器人，使用 Python 3.13、uv、SQLite 和插件化命令。AI 对话按 QQ 号接续历史，支持 DS / Luna、原生图文、查询工具，以及与独立 `#gpt` 共用的图片生成和编辑服务。

## 启动

在项目目录安装或同步锁定依赖后，可以在前台运行 Bot。按 Ctrl+C 会等待已开始的定时发送收尾，再断开 NapCat。

```powershell
uv sync --locked
uv run --no-sync robot run
```

也可以打开管理终端。

```powershell
uv run --no-sync robot-cli
```

在 `robot>` 中使用 `bot start`、`bot status`、`bot stop` 管理运行。输入 `plugin` 或 `table <表名>` 打开管理界面，Bot 停止后仍可查看和管理 SQLite 数据。`bot restart` 会等待当前实例退出，再读取配置并启动新实例。更新代码后，请退出并重新运行前台命令或管理终端。

在 CLI 中启动 Bot 后，输入 `scheduler` 查看在线定时任务。选中一行，按 `p` 暂停、`u` 恢复、`d` 删除，按 `q` 返回。QQ 的 `#定时消息` 命令操作同一批任务。离线时可用 `table scheduled_state` 查看已保存的只读快照。

`uv run --no-sync robot-cli --check-build` 只读取插件清单、入口和命令声明。发现校验错误时，命令以非零状态退出。

NapCat 连接使用既有 `config.ini` 和 `ROBOT_*` 环境覆盖，模型凭据通过对应进程的环境变量提供。不要把凭据写入对话、文档或提交文件。

使用 52vmy 服务的插件从 `ROBOT_VMY_API_TOKEN` 或本地 `config.ini` 的 `[Vmy]` / `api_token` 读取凭据。B 站登录 Cookie 放在本地 `plugins/media/bilibili/cookies.txt`。这些本地配置不随仓库提交。

## AI 对话文档

- [配置、命令与部署说明](docs/ai_talk_usage.md)
- [后续改造计划](docs/ai_talk_refactor_plan.md)
- [执行计划及各阶段进度](docs/ai_talk_execution_plan.md)
- [阶段 5 集成验收记录与待验证项](docs/ai_talk_r5_delivery.md)

本地部署前检查：

```powershell
uv run --no-sync python -X utf8 -B scripts/check_ai_talk_readiness.py
```

默认检查仅报告配置是否存在、数据库结构和非敏感设置。追加 `--probe` 才会向已配置聊天入口发出一次最小文字请求，并查询 NapCat 状态；不生成图片或发送 QQ 消息。上游、投递与用户验收分别以交付记录中的实际结果为准。
