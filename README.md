# Robot

Robot 是接入 NapCatQQ 的 QQ 机器人。群成员可以查天气、看发言排行和解析视频，机器人主人可以管理群聊和安排定时提醒。接入模型后，还可以在 QQ 里对话、生成和编辑图片。

[首次启动](#启动) · [开通功能](#开通功能) · [日常管理](#日常管理) · [排查与升级](#排查与升级)

## 在 QQ 里使用

给机器人发送 `#功能菜单`，查看已加载的命令和各自的权限要求。

| 想做什么 | 发给机器人 |
| --- | --- |
| 查天气 | `#天气 杭州` |
| 掷三个六面骰 | `#roll 3d6` |
| 看今天的群发言排行 | 在群里发 `#今日发言排行` |
| 搜索 B 站视频 | `#B站 手冲咖啡` |
| 解析视频 | 在已开通解析的群里发 B 站或抖音视频链接，也可发 B 站 QQ 分享卡片 |
| 和 AI 聊天 | `#ds 推荐三个周末活动`，也可以把前缀换成 `#luna`。发下一条消息时带上前缀即可追问 |
| 生成或编辑图片 | `#gpt 画一只戴围巾的橘猫`。编辑时，附上或引用图片，再用 `#gpt` 描述改动。发送 `#gpt 重发` 可取回已保存的结果 |

AI 命令需要先配置对应的聊天或图片服务。 [开通功能](#开通功能)

## 启动

准备一个已登录 NapCatQQ 的机器人账号和 uv。项目使用 Python 3.13，可由 uv 安装。 [NapCatQQ](https://github.com/NapNeko/NapCatQQ) · [安装 uv](https://docs.astral.sh/uv/getting-started/installation/)

1. 在 NapCat 的 OneBot 11 网络配置中启用 **HTTP 服务器**和**正向 WebSocket 服务器**。消息格式选「数组」，以便 Robot 读取图片、引用和 @。
2. 在仓库根目录创建 UTF-8 编码的 `config.ini`。将示例中的主机、端口和令牌换成 NapCat 实际设置的值。NapCat 和 Robot 在同一台机器上运行时可用 `127.0.0.1`。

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

   `self_id` 填机器人的 QQ 号，`[Owner]` 下的 `id` 填你用来管理机器人的 QQ 号。没有设置访问令牌的服务可以留空对应的令牌字段。
3. 在仓库根目录安装依赖并打开管理终端。

   ```powershell
   uv sync --locked
   uv run --no-sync robot-cli
   ```

   在 `robot>` 提示符下输入 `bot start`。用 `[Owner]` 指定的 QQ 号私聊机器人并发送 `#测试`，收到「收到了测试消息！」即完成接入。

部署时可用大写的 `ROBOT_BOT_<字段名>` 覆盖 `[Bot]` 配置，例如 `ROBOT_BOT_HOST` 和 `ROBOT_BOT_WS_TOKEN`。主人 QQ 号可用 `ROBOT_OWNER_ID` 覆盖。

## 开通功能

使用 AI 前，在启动 Robot 的环境里设置所需变量。

| 要开通的功能 | 需要配置 |
| --- | --- |
| `#ds` 对话 | 设置 `DS_API_KEY`。使用自定义服务地址时再设 `DS_BASE_URL` |
| `#luna` 对话 | 设置 `LUNA_KEY` 和 `LUNA_URL` |
| `#gpt` 生图与编辑 | 设置 `GPT_IMAGE_API_KEY` 和 `GPT_IMAGE_BASE_URL` |

模型选择、图文追问和 GIF 用法见完整指南。 [AI 对话与图片指南](docs/ai_talk_usage.md)

- **群内视频解析。** 在管理终端输入 `table feature_items`，按 `n` 新增一行。`namespace` 填 `bilibili_group`，`item` 填群号，`value` 填 `true`。B 站登录 Cookie 按 `cookie: ...` 格式保存在本地 `plugins/media/bilibili/cookies.txt`。
- **绕口令等 52vmy 功能。** 设置 `ROBOT_VMY_API_TOKEN`，也可填写本地 `config.ini` 中 `[Vmy]` 下的 `api_token`。

## 日常管理

| 在 `robot>` 输入 | 用途 |
| --- | --- |
| `bot status` | 查看当前终端里的 Bot 运行状态 |
| `bot restart` | 重启 Bot，并重新读取配置和插件代码 |
| `bot stop`、`exit` | 停止 Bot，或停止 Bot 并退出管理终端 |
| `plugin` | 查看插件状态，按 `e` 修改启用配置，按 `l` 请求重载 |
| `scheduler` | 管理在线定时任务。选中一行后按 `p` 暂停、`u` 恢复、`d` 删除 |
| `tables`、`table <表名>` | 查找和打开业务表。停机后也可用 `table scheduled_state` 查看已保存的调度快照 |
| `messages`、`command` | 查看消息日志或命令日志。按 `a` 切到全部日志 |

在表格或日志界面按 `q` 返回命令提示符，输入 `help` 查看终端命令。需要前台运行时，可在仓库根目录执行 `uv run --no-sync robot run`，用 Ctrl+C 停止。同一个 QQ 账号选择一种运行方式。

主人可以用 `#添加管理员 QQ号` 将指定账号加入 Robot 的管理员名单。执行禁言等群管命令时，机器人账号也需要具备 QQ 群里的对应权限。

### 添加一条定时提醒

主人可以发 `#定时消息` 查看用法。把下方的 `你的QQ号` 换成自己的号码，可以在下一次 20:30 收到一条私聊提醒。执行时间以 Robot 所在机器的时区为准。

```text
#定时消息 添加 1 2 20:30:00 1 你的QQ号 记得备份
```

发 `#定时消息 查看任务列表` 或打开终端的 `scheduler`，都可以查看这条任务。

## 排查与升级

- **QQ 里收不到回复。** 在 `messages` 界面按 `a`，查看是否有「WebSocket 连接已建立」。连接失败时，核对 NapCat 登录状态以及两种服务的地址、端口和令牌。
- **已连接，命令没有执行。** 在 `command` 查看命令处理记录，再用 `plugin` 检查对应插件是否加载。`#测试` 需要主人或管理员权限。
- **配置了 AI 但用不了。** 在启动 Robot 的环境中运行下面的只读检查，查看必需变量是否已配置及数据库准备状态。

```powershell
uv run --no-sync python -X utf8 -B scripts/check_ai_talk_readiness.py
```

升级前停止 Robot 并备份数据库，默认文件为 `data/robot.sqlite3`。更新代码后，用 `uv sync --locked` 同步依赖，可用 `uv run --no-sync robot-cli --check-build` 检查插件声明。从新进程按启动步骤运行 Robot，使新代码和环境变量生效。 [备份与回退步骤](docs/robot_architecture_a06_delivery.md#a06c-上线与回退)
