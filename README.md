# Robot

Robot 是接入 NapCatQQ 的 QQ 机器人。你可以在 QQ 里安排定时消息、管理群聊、解析视频链接，或者使用 AI 对话和生图。管理终端用于启停机器人、查看日志和管理插件。

## 连接 NapCat

准备一个已在 NapCatQQ 登录的机器人账号，并安装 uv。项目使用 Python 3.13，可由 uv 安装。 [NapCatQQ](https://github.com/NapNeko/NapCatQQ) · [安装 uv](https://docs.astral.sh/uv/getting-started/installation/)

在 NapCat 中启用 OneBot 11 的 HTTP 服务器和正向 WebSocket 服务器。消息格式选「数组」，这样 Robot 可以识别图片、引用和 @。在 Robot 仓库根目录创建 UTF-8 编码的 `config.ini`。

```ini
[Bot]
host = 127.0.0.1
http_port = 3000
ws_port = 3001
http_token =
ws_token =
self_id = 1000000001

[Owner]
id = 1000000002
```

`host` 和端口填 NapCat 的实际地址与端口。若 NapCat 设置了访问令牌，填入对应的 `http_token` 或 `ws_token`。把 `self_id` 换成机器人的 QQ 号，把 `[Owner]` 的 `id` 换成用于管理机器人的 QQ 号。部署时也可以用 `ROBOT_BOT_HOST`、`ROBOT_BOT_HTTP_TOKEN`、`ROBOT_BOT_WS_TOKEN`、`ROBOT_OWNER_ID` 等环境变量覆盖本地配置。

## 启动

在仓库根目录安装依赖并打开管理终端。

```powershell
uv sync --locked
uv run --no-sync robot-cli
```

在 `robot>` 提示符下启动并查看状态。

```text
bot start
bot status
```

用 `[Owner]` 中的 QQ 号私聊机器人，发送 `#测试`。收到「收到了测试消息！」即可确认机器人能接收命令和回复。

需要直接在终端运行机器人时，使用前台入口，按 Ctrl+C 停止。同一个账号选用一种运行方式。

```powershell
uv run --no-sync robot run
```

## QQ 常用命令

| 发给机器人 | 用途 |
| --- | --- |
| `#功能菜单` | 查看可用功能和命令。 |
| `#定时消息` | 主人查看定时任务用法。发送 `#定时消息 查看任务列表` 查看现有任务。 |
| `#ds 你好` 或 `#luna 你好` | 使用已配置的聊天模型，后续提问沿用当前 QQ 号的对话。 |
| `#gpt 画一只蓝色小鸟` | 使用已配置的图片服务生图。发命令时附图或引用图片可以编辑。 |
| `#gpt 重发` | 重发自己已保存的图片。 |
| B 站视频链接或 QQ 分享卡片 | 在已开启解析的群里解析视频。 |

要在下一次 20:30 收到一条私聊提醒，主人可以把下方的 `你的QQ号` 替换成自己的 QQ 号再发送。时间按 Robot 所在机器的时区计算。

```text
#定时消息 添加 1 2 20:30:00 1 你的QQ号 记得备份
```

## 终端管理

| 在 `robot>` 输入 | 可以做什么 |
| --- | --- |
| `bot status`、`bot stop`、`bot restart` | 查看状态、停止机器人或重新读取配置并启动。 |
| `plugin` | 查看插件及加载状态，按界面提示启用、禁用或请求重载。 |
| `scheduler` | 查看与 QQ 命令共用的在线任务。选中一行，按 `p` 暂停、`u` 恢复、`d` 删除、`q` 返回。 |
| `tables`、`table <表名>` | 查看业务数据。机器人停止后可用 `table scheduled_state` 查看已保存的调度快照。 |
| `messages`、`command` | 分别查看消息日志和命令日志。 |
| `help`、`exit` | 查看终端帮助，或停止机器人并退出终端。 |

## 可选服务

AI 对话和生图通过机器人进程的环境变量配置。使用前按所需功能设置模型地址和凭据。 [AI 对话、生图与编辑指南](docs/ai_talk_usage.md)

- 使用 52vmy 的功能从 `ROBOT_VMY_API_TOKEN` 或本地 `config.ini` 的 `[Vmy]` 中读取 `api_token`。
- B 站视频解析从本地 `plugins/media/bilibili/cookies.txt` 读取登录 Cookie。

## 排查与升级

- 机器人迟迟没有连接时，检查 NapCat 是否已登录，以及 HTTP 和 WebSocket 服务的地址、端口和令牌是否与配置一致。用 `messages` 查看连接记录。
- 能连接但 `#测试` 没有回复时，核对发送者是否为主人或管理员，并在 `plugin` 中检查基础命令是否已加载。用 `command` 查看命令处理结果。
- `uv run --no-sync robot-cli --check-build` 可检查插件声明。要查看 AI 配置是否就绪，可运行下面的只读检查。

```powershell
uv run --no-sync python -X utf8 -B scripts/check_ai_talk_readiness.py
```

默认数据文件为 `data/robot.sqlite3`。升级前停止机器人并备份数据库。更新代码或修改启动环境变量后，退出原终端，再按启动步骤打开新进程。 [备份、上线与回退步骤](docs/robot_architecture_a06_delivery.md#a06c-上线与回退)
