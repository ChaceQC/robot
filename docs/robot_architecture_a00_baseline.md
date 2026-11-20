# Robot A00 基线

以 `33a63e6` 的实现为准。命令用法和运行语义以源码和现有定向回归为依据。 [架构执行计划](robot_architecture_execution_plan.md#a00-建立基线)

## A00a 运行与兼容行为

### 运行入口与 Bot 生命周期

在项目目录执行 `uv sync --locked`，再用 `uv run --no-sync robot-cli` 打开终端。`uv run --no-sync python main.py` 也进入同一个 `robot_terminal.cli.app.entrypoint.main`。除单独的 `--check-build` 外，进程参数会作为初始命令逐条交给 `RobotShell.run`，之后进入 `robot>`。Shell 先创建自己的 `DbManager`，所以可以在 Bot 启动前或停止后查看业务表。 [启动说明](../README.md#启动) · [脚本入口](../pyproject.toml#L35) · [main.py](../main.py) · [参数分发](../robot_terminal/cli/app/entrypoint.py#L9) · [RobotShell](../robot_terminal/cli/app/shell.py#L17)

README 列出的 `bot start`、`bot status`、`bot stop` 和 `tui` 在这个版本会返回未知命令。实际使用的是无参数的 `start`、`status`、`stop`、`restart`，管理界面由 `plugin` 或 `table <表名>` 打开。`CliCommandRouter.dispatch` 用 `shlex.split` 拆分输入并按首词分发。 [CLI 路由](../robot_terminal/cli_core/router.py#L29) · [CLI 帮助](../robot_terminal/presenters/cli/commands.py)

| 在 `robot>` 输入 | `BotLifecycleController` 的行为 |
| --- | --- |
| `start` | 已有存活的 Bot 线程时拒绝重复启动。否则导入并构造 `Bot`，将全局 Reply 代理绑定到 `bot.reply`，加载插件，再启动运行 `bot.run` 的守护线程 `robot-bot`。 [启动和绑定](../robot_terminal/cli_core/bot_lifecycle.py#L31) · [Reply 代理](../robot_napcat/api/utils.py#L6) |
| `status` | 根据线程是否存在、是否存活及 `bot.running` 显示未启动、运行中、连接或退出中、已停止。`bot.running` 反映 WebSocket 运行循环的状态，连接建立之前即可为真。 [状态查询](../robot_terminal/cli_core/bot_lifecycle.py#L91) · [WebSocketRuntime.start](../robot_core/websocket/runtime.py#L84) |
| `stop` | 同步调用 `Bot.stop` 后再等待 Bot 线程，线程等待上限为 5 秒。若线程仍存活则保留引用，否则清空引用。退出 Shell 也会调用停止流程。 [CLI 停止](../robot_terminal/cli_core/bot_lifecycle.py#L56) · [Shell 退出](../robot_terminal/cli/app/shell.py#L90) |
| `restart` | 先停止旧实例，若线程仍在退出则结束本次请求。旧线程退出后，`BotRuntimeReloader.reload` 使 import 缓存失效，并从 `sys.modules` 移除匹配的核心、NapCat 和插件模块，随后重新启动。 [CLI 重启](../robot_terminal/cli_core/bot_lifecycle.py#L82) · [模块重载](../robot_terminal/cli_core/runtime.py#L29) |

`BotServiceFactory.create_base_services` 已经参与装配，但分别构造 `Config()`、`get_storage()` 和 `Reply()`。Reply 继承的 `NapCatClient` 自行初始化配置，全局 Reply 代理由 CLI 绑定。消息统计线程在 Bot 构造时启动，调度线程在插件 `setup` 时启动。A01 才会统一配置、存储和 Reply 的装配，将线程启动移至运行阶段，增加 `robot run` 并改造 CLI 重启。 [当前工厂](../robot_core/application/factory.py#L29) · [NapCatClient](../robot_napcat/api/client.py#L105) · [统计线程](../robot_core/commands/services.py#L19) · [A01](robot_architecture_execution_plan.md#a01-统一应用入口与生命周期)

### 插件和小功能管理

`plugin` 经 `CliTuiNavigator.open_table_tui` 打开 `plugin_state`，`table plugin_features` 可直接打开小功能视图。TUI 的 `p` 和 `f` 切换两个视图。选中一行后，`e` 切换启用配置，`l` 请求重载，`c` 清除本行的重载标记。动作经 `RobotTuiActionMixin`、`TableActionController`、`PluginStateActions` 或 `PluginFeatureActions`，最终通过 `DbManager` 和 `TerminalTableActionService` 写入 SQLite。 [CLI 导航](../robot_terminal/cli_core/navigation.py#L29) · [TUI 按键](../robot_terminal/tui_core/app/layout/bindings/registry/registry.py) · [TUI 动作](../robot_terminal/tui/app/actions/mixin/mixin.py) · [动作分发](../robot_terminal/tui_core/actions/controllers/tables/controller/controller.py) · [插件动作](../robot_terminal/tui_core/actions/controllers/plugin_state/actions/actions.py) · [小功能动作](../robot_terminal/tui_core/actions/controllers/plugin_features/actions/actions.py) · [写入服务](../robot_terminal/services/table_service/actions.py)

插件状态以名称为键，小功能状态以插件名和功能名为键。小功能的启停与重载都会为所属插件设置重载标记。清除小功能自身的标记后，所属插件的标记仍由插件行的清除动作或后续加载处理。`PluginContext.command` 在注册时读取小功能的启用配置，更新状态并跳过禁用的小功能。 [插件状态](../robot_core/persistence/repositories/plugins/state.py) · [小功能状态](../robot_core/persistence/repositories/plugins/features.py#L64) · [加载前处理](../robot_core/plugins/loading/state.py#L21) · [命令注册](../robot_core/plugins/runtime/context.py#L27)

`33a63e6` 已把运行期同步移到 `BotPluginCoordinator` 的 `robot-plugin-sync` 守护线程，默认每 2 秒检查 SQLite。`PluginRuntimeSynchronizer.sync` 卸载禁用的插件，加载已启用但未加载的插件，消费显式重载请求。加载失败时依赖重载请求重试。卸载先移除命令，再同步执行 `setup(context)` 返回的清理回调。重载重新执行插件入口及 `setup`，入口经常规 import 使用的模块可能仍在缓存里。 [协调线程](../robot_core/application/services.py#L14) · [同步规则](../robot_core/plugins/runtime/synchronizer.py#L14) · [入口加载](../robot_core/plugins/loading/setup_executor.py#L18) · [动态导入](../robot_core/plugins/discovery/importer.py) · [卸载回调](../robot_core/plugins/runtime/registry.py#L33)

`Bot.stop` 先让协调器停止同步并卸载插件，再关闭 WebSocket。调度器的回调 `TaskScheduler.stop` 设停止事件，等待正在执行的发送结束，取消剩余事件并保存快照。运行循环退出后，`Bot.shutdown` 关闭并刷新消息统计。A01c 还要补齐应用层停止接受新业务工作的顺序。现有 transport 回归用阻塞的模拟插件同步和假 WebSocket，验证同步期间 API 回包仍被接收循环处理。 [Bot 停机](../robot_core/application/bot.py#L43) · [调度清理](../plugins/scheduler/services/task_scheduler.py#L122) · [A01c](robot_architecture_execution_plan.md#a01c-明确停机顺序) · [transport 回归](../tests/test_websocket_api_transport.py#L238)

### 构建检查

`uv run --no-sync robot-cli --check-build` 走独立参数分支。`check_build` 构造真实 `Bot`，调用 `load_plugins`，再用 `PluginFeatureManifestValidator.validate` 核对已注册功能的清单说明，用 `validate_static` 核对插件目录中静态推断和声明的功能。成功退出码为 0，并报告插件、命令和功能数量。异常、插件加载失败或任一清单检查失败均返回 1。当前分支未调用 `Bot.run`，但会初始化 SQLite、启动统计线程，并执行已启用插件的 `setup`，含调度线程。A01f 才会改为只读取声明并保留失败退出码。 [参数分支](../robot_terminal/cli/app/entrypoint.py#L9) · [check_build](../robot_terminal/cli/app/build_check.py#L6) · [清单校验器](../robot_core/plugins/validation/feature_manifest/validator.py) · [A01f](robot_architecture_execution_plan.md#a01f-让构建检查读取声明)

### QQ 定时消息与终端快照

QQ 事件由 `WebSocketReceiveLoop` 交给 `Bot.process_pipeline`，经 `MessageEventPipeline`、`CommandRouter.match` 进入命令处理。调度功能注册 `owner` 权限的文本前缀 `#定时消息`，由 `SchedulerController.to_open` 读取首段文本。仅发送 `#定时消息` 会显示菜单。群聊回复会 @ 发起人，私聊回复发回该用户。 [接收循环](../robot_core/websocket/services.py#L153) · [事件处理](../robot_core/events/pipeline.py#L18) · [命令路由](../robot_core/commands/router.py#L140) · [调度命令注册](../plugins/scheduler/features/scheduler.py#L6) · [控制器](../plugins/scheduler/features/controller.py#L57)

| 输入 | 行为 |
| --- | --- |
| `#定时消息 添加 <目标类型> <执行方式> [星期] <时间> <次数> <目标> <消息>` | 目标类型 `1/2/3/4` 对应单好友、单群、多好友、多群，多目标用英文逗号分隔。方式 `1` 填间隔秒数，`2` 填每日的 `HH:MM:SS`，`3` 填星期 `1–7`（周一到周日）和 `HH:MM:SS`。菜单要求正的秒数和次数。 |
| `#定时消息 查看任务列表`、`#定时消息 查看任务详细 <ID>` | 列表显示内存中的 ID、执行方式、状态、次数和下次执行时间。详情还返回发送目标和消息。 |
| `#定时消息 暂停 <ID>`、`#定时消息 恢复 <ID>`、`#定时消息 删除 <ID>`、`#定时消息 清空已完成任务` | 暂停取消待执行事件，恢复重算下次执行时间，删除取消事件并移除任务。变更会保存到 SQLite。 |

间隔消息示例为 `#定时消息 添加 1 1 60 2 123 晚上八点  开会讨论 hello world`。控制器会从首段去掉命令参数，保留消息正文内部的空格和其他消息段。`format_messages` 将文本、@、QQ 表情和图片转为可保存的消息，图片在创建任务时保存为本地文件路径。 [QQ 菜单](../plugins/scheduler/features/menu.py) · [消息解析](../plugins/scheduler/features/controller.py) · [段格式转换](../plugins/scheduler/services/message_formatter.py) · [正文回归](../tests/test_plugin_regressions.py#L94)

`scheduler.setup` 创建控制器，先恢复任务，再注册命令并启动线程，最后把 `TaskScheduler.stop` 交给插件加载器。新建间隔任务约 1 秒后第一次执行，后续按间隔排期。每日和每周任务采用本机时间。`ScheduledTask.execute` 按发送尝试增加 `executions` 并在达到次数后完成，发送抛错也会计入。投递按保存的函数名分发至 `delivery.to_user`、`to_group`、`to_users` 或 `to_groups`，目前通过全局 Reply 代理发送，多目标顺序投递。 [插件入口](../plugins/scheduler/main.py#L9) · [排期与计次](../plugins/scheduler/services/task_models.py#L55) · [投递函数](../plugins/scheduler/services/delivery.py)

调度通过 `SchedulerStateStore` 从全局 SQLite 单例读写 `scheduled_state` 的 `tasks` 行。其 `value` 是 Python 列表 `[next_id, task, ...]` 序列化成的 pickle BLOB。恢复保留业务 ID 和状态，忽略内部保存任务的 ID 0，只将启用任务排入队列。未来的 `next_run` 会保留，缺失或过期的间隔任务从当前时间加间隔重新排期。 [快照格式](../plugins/scheduler/services/task_persistence.py#L9) · [SQLite 读写](../robot_core/persistence/repositories/scheduler.py#L8) · [序列化](../robot_core/persistence/storage/serialization.py#L7) · [恢复实现](../plugins/scheduler/services/task_scheduler.py#L135) · [恢复时间回归](../tests/test_plugin_regressions.py#L71) · [运行中删除回归](../tests/test_plugin_regressions.py#L45)

`table scheduled_state` 显示快照的 `key`、`bytes`（SQL `length(value)`）及 `updated_at`。`33a63e6` 已将这张表设为只读，详情引导使用 QQ 命令管理任务。A02 计划注入存储和 Reply，并接通终端的在线任务查询、暂停、恢复和删除。 [终端查询](../robot_terminal/services/table_service/queries.py#L50) · [只读详情](../robot_terminal/presenters/tables/detail.py#L15) · [A02](robot_architecture_execution_plan.md#a02-把调度做成第一个业务模块)

### AI 对话与生图

- `#ds`、`#luna` 由对话插件的消息路由处理，显式前缀优先。设置允许时也可 @ 机器人或引用已确认的 AI 对话回复，本人引用沿用原模型入口。群聊和私聊按 QQ 号共用历史，每轮发往发起消息的位置。对话和独立生图均按来源事件键去重。 [对话入口](../plugins/ai_talk/features/ai_talk.py) · [触发与来源](../plugins/ai_talk/messaging/inputs.py#L105) · [投递目标](../plugins/_shared/ai_media/sending.py#L63)
- `#gpt` 生成 PNG，`#gptgif` 生成 GIF。两者共用一条 `#gpt` 前缀路由，处理器校验完整命令。编辑可同时使用引用和附带的静态图片，引用图片在前，各自保持消息内顺序。独立生图的新事件即使参数相同也会再生成。AI 生图工具会按请求键或参数签名复用结果，用户明确要求重新生成时可另开操作。 [独立生图入口](../plugins/gpt_image/features/gpt_image.py) · [共享生成服务](../plugins/_shared/ai_media/generation.py#L67)
- 同一 QQ 号在两种模型入口、群聊和私聊之间只占一个对话名额。每轮自行启动守护线程，进程内活动轮数受 `max_active_requests` 限制，默认 4。`#ds 停止`、`#luna 停止` 或清空会话会释放名额，使旧工作副本失效，用户可立即重新提问。已开始的同步 I/O 可能继续，`bounded_call` 的后台操作上限是 32。 [对话名额](../plugins/ai_talk/sessions/state.py#L166) · [停止](../plugins/ai_talk/sessions/state.py#L247) · [默认设置](../plugins/ai_talk/settings/runtime.py#L43) · [限时 I/O](../robot_core/foundation/bounded_io.py)
- 独立生图与两个插件的图片重发也自行启动守护线程。AI 生图工具与独立生图共享同一 SQLite 库的生成名额，同一 QQ 号同一时刻只能运行一个生成操作。库内并发受 `max_active_image_generations` 限制，默认 2。独立生图没有停止命令。对话停止时，仍在执行的同步生图继续占用生成名额。迟到的成功图片可以保存和结算，用户可另行重发。 [独立生图线程](../plugins/gpt_image/features/gpt_image.py#L153) · [生图名额](../robot_core/persistence/repositories/image_operations.py#L44) · [迟到结果处理](../plugins/_shared/ai_media/generation.py#L148)
- 对话先在同一事务保存历史、结果和一轮计次，普通用户限 100 轮，主人不受准入上限。以已确认结果形成的部分答复也计一轮，未结算的失败或停止不扣轮次。图片按已成功保存的生成操作原子计一次，两个入口共享按 QQ 号的 `gpt_image` 计数，与对话轮次独立。上游明确拒绝或结果未确认时不计成功，未知生成不自动重试。 [对话结算](../plugins/ai_talk/services/executor.py#L572) · [会话事务](../robot_core/persistence/repositories/ai.py#L92) · [图片结算](../robot_core/persistence/repositories/image_operations.py#L105)
- 最终结果先保存，再尝试投递一次。实际消息 ID 才能确认 `sent`，明确拒绝或发送准备失败记为 `failed`，已发起投递后超时、断连或无有效回执记为 `unknown`，发送前停止记为 `skipped`。投递失败或回执未知时保留结果和已结算次数。重启将残留的 `sending` 改为 `unknown`，不重放工具或发送。晚到的真实回执只更新原投递。 [文本投递](../plugins/_shared/ai_media/delivery.py) · [图片投递](../plugins/_shared/ai_media/image_delivery.py) · [回执与恢复](../robot_core/persistence/repositories/ai_runtime.py#L62)
- `#ds 重发图片`、`#luna 重发图片`、`#gpt 重发` 和 `#gptgif 重发` 取本人最近一批已保存的图片，投递到本次命令的位置。独立生图命令也可用「重发图片」。重发新建投递记录，直接复用图片，无需调用模型或生成上游，也不扣次数。 [重发选图](../plugins/_shared/ai_media/generation.py#L187) · [图片投递记录](../robot_core/persistence/repositories/image_operations.py#L150)

上述行为由 `33a63e6` 的插件线程、会话名额和生成名额管理。A04 计划让应用持有执行器，统一接收对话、独立生图、图片重发和到期发送。 [A04](robot_architecture_execution_plan.md#a04-统一耗时任务的运行方式)

## A00b 旧数据样本

### 调度快照

合成快照保留旧版 `[next_id, task, ...]` 结构、发送函数名和消息段的元组类型。验证用 `SQLiteStorage.save_scheduler_state` 写入临时库，关闭连接后重新打开，再通过 `SchedulerStateStore` 和 `TaskScheduler.load_tasks` 恢复。 [合成快照](../tests/fixtures/scheduler_legacy_snapshot.py) · [验证用例](../tests/test_architecture_a00_baseline.py)

恢复时将时钟固定在 `1_700_000_000`，并核对下一个任务 ID 仍为 `73`。

| 任务 ID | 恢复状态 | 恢复的 `next_run` | 发送目标 |
| --- | --- | --- | --- |
| 3 | 启用 | `1_700_000_010.25`，保留原值 | 单人 `101` |
| 8 | 启用 | `1_700_000_020`，保留原值 | 单群 `201` |
| 15 | 启用 | `1_700_000_045`，旧记录缺少字段，恢复时加 45 秒 | 多人 `102,103` |
| 24 | 启用 | `1_700_000_060`，保留原值 | 多群 `202,203` |
| 41 | 暂停 | `1_700_000_005`，保留原值 | 单人 `104`，恢复后维持暂停 |

时钟推进到 `1_700_000_060` 后，4 条启用任务通过模拟 Reply 向 6 个合成目标投递。暂停任务保持在队列之外。从仓库根目录运行以下用例即可复现。

```powershell
uv run --no-sync python -X utf8 -B -m unittest tests.test_architecture_a00_baseline
```

### AI 计次与投递

复用以下用例中的消息、临时 SQLite、模拟 Reply 和聊天模型。R4 还模拟生图上游。从仓库根目录运行 `uv run --no-sync python -X utf8 -B -m unittest`，将表中的用例名作为参数。

| 基线内容 | unittest 用例 |
| --- | --- |
| 结算事务失败可回滚，同一结果只扣一次 | `tests.test_ai_talk_r3.ExecutorTests.test_settlement_is_atomic_idempotent_and_rolls_back_on_storage_failure` [R3](../tests/test_ai_talk_r3.py#L266) |
| 明确失败与回执未知分别保存，保留原结果与单次结算 | `tests.test_ai_talk_r3.ExecutorTests.test_delivery_failure_and_unknown_are_saved_separately_without_regeneration` [R3](../tests/test_ai_talk_r3.py#L370) |
| 重启恢复工具检查点，保留未知投递，未重放请求 | `tests.test_ai_talk_r3.ExecutorTests.test_restart_recovers_checkpoint_without_replay_and_preserves_unknown_delivery` [R3](../tests/test_ai_talk_r3.py#L490) |
| 两入口共享按人互斥、全局生成名额和额度，额度耗尽仍可重发 | `tests.test_ai_talk_r4.ImageGenerationTests.test_shared_user_lock_global_capacity_quota_and_resend_across_entries` [R4](../tests/test_ai_talk_r4.py#L239) |
| 发送失败后可从两个入口重发，重发无需上游凭据且不扣次 | `tests.test_ai_talk_r4.ImageGenerationTests.test_failed_delivery_reuses_saved_result_without_credentials_or_extra_charge` [R4](../tests/test_ai_talk_r4.py#L311) |
| 晚到回执补记原投递，最新重发回执和计次仍保持正确 | `tests.test_ai_talk_r4.ImageGenerationTests.test_late_image_receipt_does_not_overwrite_a_new_resend_or_duplicate_charge` [R4](../tests/test_ai_talk_r4.py#L466) |

配置检查沿用 R5 的合成凭据用例，只记录配置是否齐备和探测状态。A00 的配置用例为 `not_probed`。 [配置检查回归](../tests/test_ai_talk_r5.py#L48)

## 本地验证记录

在 `33a63e6` 工作区完成 12 项定向验证。A00a 的 4 项已有回归覆盖调度命令消息正文、旧间隔任务恢复、执行中删除任务和插件同步期间处理回包。A00b 的 8 项覆盖合成快照、表中的 6 项 AI 回归和 R5 配置检查。状态与投递结论来自临时库和模拟服务。
