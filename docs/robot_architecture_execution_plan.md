# Robot 整体架构改进方案与执行步骤

以 Git 提交 `33a63e6` 为改造基线。该版本已将插件同步移出 WebSocket 收包循环，接入调度器的停止回调，并将终端的定时任务快照设为只读。

Robot 采用单机模块化单体。一个 Robot 运行实例管理 NapCat 连接、插件、后台任务和 SQLite。QQ、CLI 和 TUI 是业务入口。群管、调度、AI 和内容插件各自持有业务规则和持久化操作。先把独立运行入口和调度模块做通，再按实际用到的能力迁移其他模块。

## 当前结构与改造理由

| 当前结构 | 对维护的影响 | 目标结构 |
| --- | --- | --- |
| CLI 构造 Bot、绑定全局 Reply、加载插件并启动后台线程。构建检查另行构造 Bot 并运行插件 setup。 | 入口之间的装配不一致，检查声明也可能启动调度。 | 应用统一装配和管理生命周期。构建检查验证声明，运行入口启动服务和资源。 |
| 核心直接使用 NapCat 消息类型，NapCat 客户端继承核心配置。 | 更改协议或配置会跨包影响命令与插件。 | NapCat 负责协议转换和发送。核心处理内部事件和权限，适配器接收装配层传入的配置。 |
| 定时任务规则在插件里，数据通过核心存储单例访问。终端另有按表查询和管理入口。 | 同一业务的状态、规则与操作分散，终端难以复用 QQ 命令的行为。 | 调度模块提供共同的业务操作。SQLite 层管理连接、事务和迁移，各模块管理本域读写。 |
| AI 对话、生图和调度分别管理线程。 | 并发、取消、停止和运行状态要沿多条路径核对。 | 应用管理后台任务的执行与收尾。计次、投递和重启恢复由各模块决定。 |

[CLI 生命周期](../robot_terminal/cli_core/bot_lifecycle.py) · [构建检查](../robot_terminal/cli/app/build_check.py) · [NapCat 请求](../robot_napcat/api/client.py) · [SQLite 仓储装配](../robot_core/persistence/storage/repositories.py)

## 目标架构

```mermaid
flowchart LR
    QQ["QQ / NapCat"]
    UI["CLI / TUI"]
    Run["robot run"]
    DB[("SQLite")]
    subgraph App["Robot 应用"]
        Boot["应用装配与启停"]
        Nap["NapCat 适配器"]
        Router["事件路由与权限"]
        Admin["管理服务"]
        Features["业务模块 · 群管 / 调度 / AI / 内容"]
        Jobs["后台任务执行器"]
        Boot --> Nap
        Boot --> Router
        Boot --> Admin
        Boot --> Jobs
        Nap -->|内部事件| Router
        Router --> Features
        Admin --> Router
        Admin --> Features
        Features -->|提交耗时任务| Jobs
    end
    QQ <-->|事件与回复| Nap
    UI --> Admin
    Run --> Boot
    Features -->|业务仓储| DB
    Router -->|权限状态| DB
```

- **应用装配。** 从现有 `BotServiceFactory` 演进，由它提供同一次运行所需的配置、存储、Reply 和执行资源。具体适配器在此处连接到内部接口。插件清单仍用于发现和启停。运行入口与管理入口复用这套装配。
- **业务模块。** 从现有 `plugins/` 渐进迁移。一个模块放在一起维护命令、规则、状态和所需的外部服务。群管使用核心权限判定，定时任务负责调度状态，AI 对话负责会话和计次，生图与对话复用既有图片服务。
- **NapCat 适配。** 在接收端解析协议消息，转成路由和业务实际使用的字段。出站复用 Reply 的 WebSocket 回包匹配和 HTTP 回退策略。只有尚未提交的 WebSocket 请求才允许回退，已提交请求的失败继续按投递结果处理。
- **后台运行。** 从现有并发限制和取消机制出发，统一任务接收、运行跟踪和停机收尾。调度模块继续记录下次执行时间，AI 模块继续区分模型结果、额度结算和 QQ 回执。各模块按自身业务含义决定恢复动作。

## 迁移顺序

| 阶段 | 步骤 | 可交付结果 |
| --- | --- | --- |
| A00 基线 | `A00a` 至 `A00b` | 现有入口、兼容行为和旧数据样本。 |
| A01 应用运行 | `A01a` 至 `A01f` | 统一装配、独立入口、常用 CLI 命令与只读构建检查。 |
| A02 调度试点 | `A02a` 至 `A02e` | QQ 与终端共用调度操作，旧任务可以恢复和继续执行。 |
| A03 消息链路 | `A03a` 至 `A03d` | NapCat 协议到内部事件的转换清晰，普通消息的前置 I/O 和排队时间可核对。 |
| A04 后台执行 | `A04a` 至 `A04e` | AI、独立生图与调度发送使用应用持有的执行资源。 |
| A05 管理与后续迁移 | `A05a` 至 `A05e` | 插件管理复用应用服务，内容插件有可参考的迁移实例。 |
| A06 交付 | `A06a` 至 `A06c` | 基于实际证据的验收记录、上线和回退方案。 |

先完成 A01 和 A02 的最小可用版本。步骤中列出的前置用于安排顺序。没有共同写入路径的步骤可以并行，每次实施以一个编号和对应验收为单位。

## A00 建立基线

[A00 基线和验收记录](robot_architecture_a00_baseline.md)

### A00a 记录现有运行方式

以 `33a63e6` 为起点，记录 `robot-cli`、`bot start/status/stop/restart`、插件启停与重载、构建检查的调用路径。记录 `#定时消息` 的现有用法，以及 AI 和生图入口当前采用的并发、计次和投递语义。

验收时能追溯每个外部入口到对应实现，并区分旧版行为、计划改动与已完成修复。复用现有测试中的消息与临时 SQLite 样本。 [启动说明](../README.md) · [定时任务回归](../tests/test_plugin_regressions.py) · [AI 用法](ai_talk_usage.md)

### A00b 固定旧数据样本

依赖 `A00a`。选取脱敏或构造的旧版调度快照，覆盖任务 ID、已暂停任务、已有下次执行时间、缺少 `next_run` 的旧任务和存量任务的发送目标。选取现有 AI 回归样本作为计次和投递基线。后续定向验证使用内存或临时 SQLite 与模拟 Reply，配置检查只记录凭据是否可用。

验收时能用与运行库同样的格式恢复样本，并核对任务 ID、状态和下一次执行时间。 [调度快照格式](../plugins/scheduler/services/task_persistence.py) · [旧任务恢复逻辑](../plugins/scheduler/services/task_models.py) · [AI 持久化用例](../tests/test_ai_talk_r3.py)

## A01 统一应用入口与生命周期

### A01a 统一运行时装配

依赖 `A00a`。让 `BotServiceFactory` 成为组装 Bot 的共同入口。配置和数据库路径由该入口一次解析，核心和 Reply 使用同一来源的配置。先将 Reply 的绑定放入这一装配路径，让 CLI 和未来的前台入口加载插件时拿到同一个 Reply。迁移中的插件可继续经现有代理取到该运行实例的 Reply。

验收时使用模拟配置与存储构造应用，确认运行时、插件和管理操作看到同一份依赖。 [当前装配](../robot_core/application/factory.py) · [Reply 代理](../robot_napcat/api/utils.py)

### A01b 将线程启动移到运行阶段

依赖 `A01a`。先将消息统计线程的启动从构造器移到运行阶段。把插件装配与资源激活的语义写清楚，优先让调度插件通过应用调用的启动动作创建线程，继续使用现有的停止回调。现有无后台资源的插件可沿用当前注册入口。

验收时构造应用和收集调度命令产生的线程数为零。正式运行时统计和调度线程各启动一次，停用和退出均能调用对应清理。 [消息统计线程](../robot_core/commands/services.py) · [插件入口执行](../robot_core/plugins/loading/setup_executor.py) · [调度插件入口](../plugins/scheduler/main.py)

### A01c 明确停机顺序

依赖 `A01b`。应用先停止接受新的业务工作和插件同步，再让调度器已开始的发送按现有超时收尾。NapCat 在待发送工作收尾期间仍处理回包。随后关闭连接，刷新统计并释放本次运行持有的资源。内嵌模式的终端将其持有的存储保留至退出。A04 接入的后台工作沿用同一停机顺序。

验收时用模拟收发与一项正在运行的调度工作验证停止顺序。停止期间不再派发新的任务，已有的任务可以完成后保存进度。 [Bot 运行与停止](../robot_core/application/bot.py) · [插件同步](../robot_core/application/services.py)

### A01d 增加前台运行命令

依赖 `A01c`。在 `pyproject.toml` 增加 `robot` 命令入口，先支持 `uv run --no-sync robot run`。让入口调用共同装配和运行方法，连接、重连、日志和 Ctrl+C 清理由应用处理。文档写明安装或同步项目之后再执行新增命令。

验收时用受控 NapCat 和临时库启动前台入口，能连接、处理一条约定事件并干净退出。 `robot-cli` 仍可通过已有脚本入口打开。 [当前脚本入口](../pyproject.toml)

### A01e 让 CLI 复用应用服务

依赖 `A01d`。将 CLI 的启动、停止和状态查询交给共同应用入口。 `bot restart` 在旧实例收尾后重新装配 Bot。同步更新帮助，说明重启实例会重新应用配置，代码更新随运行进程重启生效。待 CLI 入口跑通后移除由终端清理 `sys.modules` 的路径。

验收时按 `start → status → stop → start → restart` 顺序操作，确认每次只有一个有效 Bot 实例，CLI 在 Bot 停止后仍能管理离线数据。 [CLI 启停](../robot_terminal/cli_core/bot_lifecycle.py)

### A01f 让构建检查读取声明

依赖 `A01b`。让 `robot-cli --check-build` 直接检查插件清单、入口文件和命令元数据，复用现有静态校验。运行时才能决定的注册规则用传入模拟依赖的定向用例核对。构建检查只做声明校验并保留失败退出码。

验收时用一个完整清单和一个缺项清单核对退出码。执行检查不会构造真实 Bot、启动线程、调用 NapCat 或打开运行数据库。 [现有检查入口](../robot_terminal/cli/app/build_check.py) · [静态校验](../robot_core/plugins/validation/feature_manifest/validator.py)

### A01 本地验收

- 前台和 CLI 使用共同装配。用临时 SQLite 核对 Bot、终端和旧插件使用同一存储，Reply 和 Bot 读取同一份配置。构造 Bot 与收集调度命令时没有新增线程。启动、停用和退出时核对了统计与调度线程的生命周期。
- 实际运行 `uv run --no-sync robot run` 连接本机模拟 NapCat，处理两条调度命令。第一项开始发送后按 Ctrl+C，并在停机期间回传响应。连接正常关闭，进程退出码为 0，快照中第一项执行一次，第二项仍待执行。
- 执行 `bot start → bot status → bot stop → bot start → bot restart`，任一时刻仅有一个有效连接。停止期间可以管理插件状态。重启读取新配置并切换到新数据库路径。
- `uv run --no-sync robot-cli --check-build` 检查了仓库中的 64 项静态功能。完整清单返回 0，缺少功能说明的清单返回 1。禁止启动线程、打开 SQLite、写文件和连接网络时，检查仍得到相同结果。

## A02 把调度做成第一个业务模块

### A02a 传入调度所需的存储和发送服务

依赖 `A00b`、`A01a`、`A01b`。让调度模块从应用获取仓储和 Reply。先替换调度的数据单例和全局发送代理，保持快照格式。定时任务下一次运行时间的计算、投递和状态由调度模块负责。

验收时分别为两个调度实例传入独立的临时库和模拟发送端。每个实例只读写自己的任务，仍能读 `A00b` 的旧格式。 [调度数据访问](../plugins/scheduler/services/task_persistence.py) · [调度投递](../plugins/scheduler/services/delivery.py)

### A02b 为调度操作提供共同调用入口

依赖 `A02a`。复用现有调度器的创建、查询、暂停、恢复和删除方法。只在 QQ 命令入口解析目标、时间和次数，业务操作接收格式明确的参数。持久化任务保留原有任务 ID 与发送函数名，应用控制层传递操作请求和结果。

验收时使用同一旧任务分别走 QQ 命令入口和直接业务调用，确认暂停、恢复和删除的持久化结果一致。 [QQ 调度命令](../plugins/scheduler/features/controller.py) · [调度业务方法](../plugins/scheduler/services/task_scheduler.py)

### A02c 接通终端查询和暂停

依赖 `A01e`、`A02b`。先在终端通过管理服务调用调度的列表和暂停方法。现有快照表继续用于查看已保存数据。离线时，终端能显示快照，在线任务管理界面显示调度服务实际是否可用。

验收时在终端暂停一条任务，回到 QQ 查询能看到相同状态。重启后的下一次执行时间和暂停状态符合调度规则。 [已有 CLI 路由](../robot_terminal/cli_core/router.py) · [快照界面](../robot_terminal/presenters/tables/detail.py)

### A02d 接通终端恢复与删除

依赖 `A02c`。使用同一个调度服务完成恢复和删除。通过已有终端交互选择任务并回显操作结果，让状态更新与事件取消由调度器完成。

验收时删除一条待发送任务后，推进模拟时钟并执行周期保存。任务既不发送，也不会被写回快照。 [调度删除](../plugins/scheduler/services/task_scheduler.py) · [终端动作入口](../robot_terminal/tui/app/actions/mixin/mixin.py)

### A02e 验收第一个可用版本

依赖 `A01f`、`A02d`。在临时库中从旧快照开始，用前台入口和 CLI 内嵌入口分别验证启动、查询、暂停、恢复与一次到期发送。验证插件重载仍会等旧调度器停止，运行中的发送仍按一次最终结果保存。

验收通过后记录这一版的 Git 提交和验证命令。它是后续消息及后台任务改造的回退点。 [既有调度回归](../tests/test_plugin_regressions.py)

### A02 本地验收

实现提交 `1cd800d` 是 A02 的回退点。验收使用临时 SQLite、模拟时钟和模拟 NapCat。

- 两个调度实例分别使用自己的库和发送端。A00b 快照恢复后保留任务 ID、发送函数名、暂停状态和未到期的执行时间，缺少 `next_run` 的旧任务重新排期。删除待发任务后，推进时钟再保存，任务没有投递，也没有出现在快照中。 [旧快照与隔离验收](../tests/test_architecture_a00_baseline.py)
- 用同一份旧快照分别通过 QQ 命令和直接业务调用暂停、恢复、删除任务，三个步骤保存的结果逐项一致。每日和每周任务的时间参数可以写入并读回旧快照格式。
- 前台入口通过模拟 WebSocket 处理 QQ 查询、暂停和恢复。样本任务到期后发送一次，退出后重新打开库，核对该任务的已完成状态和计次。 [前台验收](../tests/test_architecture_a02_foreground.py)
- CLI 的 `scheduler` 使用在线调度器。终端暂停后，QQ 查到同一状态。重启后，暂停状态和仍在等待的任务时间都可恢复。终端恢复并删除任务后，重载等待旧实例的在途发送结束，新实例读取到一次执行结果。重载前取得的命令处理器无法覆盖新快照。停止 Bot 后仍能查看 `scheduled_state` 快照。 [CLI 与重载验收](../tests/test_architecture_a02_cli.py)

在项目目录运行以下命令，6 项定向用例和 64 项静态功能检查通过。

```powershell
$a02Cases = @(
    'tests.test_architecture_a00_baseline'
    'tests.test_architecture_a02_cli'
    'tests.test_architecture_a02_foreground'
    'tests.test_plugin_regressions.PluginRegressionTests.test_delete_running_task_prevents_rescheduling'
    'tests.test_plugin_regressions.PluginRegressionTests.test_restore_interval_preserves_due_time_and_handles_old_snapshots'
    'tests.test_plugin_regressions.PluginRegressionTests.test_scheduler_preserves_entire_message_for_every_target_and_schedule'
)
uv run --no-sync python -X utf8 -B -m unittest @a02Cases
uv run --no-sync robot-cli --check-build
```

## A03 明确消息入口与路由

### A03a 确定内部事件字段

依赖 `A02e`。先从普通文本、群事件和带引用消息三条现有路径梳理路由所需字段，包括事件类型、会话、发送者、消息 ID 和消息段。优先复用可用的类型。NapCat 适配器解析验证一次，未迁移的插件继续使用现有消息接口。

验收时同一原始事件得到相同的命令、会话归属和权限结论。 [NapCat 事件解析](../robot_napcat/message/parser.py) · [内部事件字段](../robot_core/events/model.py) · [命令路由用例](../tests/test_command_router_index.py)

### A03b 将路由与权限作为运行时组件装配

依赖 `A03a`。让应用直接组合路由器、权限服务和命令执行器，逐步收掉 `Bot → Command → PermissionService` 继承链。把第一批调用迁到这三个显式依赖上。现有事件类型、权限和命令去重规则仍作为兼容基准。

验收时用同一组群聊、私聊和通知事件比对路由结果及权限拒绝。重载期间其他插件的命令可正常匹配，重载完成后应用目标插件的启停配置。 [命令装配](../robot_core/application/factory.py) · [权限服务](../robot_core/security/permissions.py)

### A03c 记录事件排队时间

依赖 `A03a`。在收包提交到执行线程时记录单调时钟，将排队时间接入现有慢消息日志。用现有的解析、补齐和命令耗时对照排队时间，定位接下来需要迁移的耗时操作。NapCat RPC 回包继续由收包循环直接分流。

验收时把测试线程池设为一个工作线程，用模拟慢任务制造排队。后续普通事件有可核对的排队记录，RPC 回包仍由既有回包逻辑及时处理。 [线程池分发](../robot_core/websocket/services.py) · [分段耗时](../robot_core/events/pipeline.py) · [RPC 定向回归](../tests/test_websocket_api_transport.py)

### A03d 按需读取引用与显示名

依赖 `A03b`、`A03c`。普通路由和日志先用事件字段和缓存，仅由需要引用正文或图片的功能调用现有查询逻辑。先迁 AI 对话和独立生图的引用输入，保证引用位置校验、图片顺序和找不到消息的提示一致。

验收时普通群聊引用缓存之外的消息能完成路由，前置 NapCat 查询次数为零。通过一条 AI 引用和一条生图引用确认所需内容仍能读取。 [引用解析](../robot_core/events/replies.py) · [AI 输入](../plugins/ai_talk/messaging/inputs.py) · [生图处理](../plugins/gpt_image/features/gpt_image.py)

### A03 本地验收

- A03a。群文本、私聊引用、被拒绝的私聊和群通知通过 NapCat 适配器后，命令匹配、会话 ID 和权限判定与原入口一致。插件继续收到同一个 `Message` 对象。 [事件转换回归](../tests/test_raw_event_fast_path.py)
- A03b。用前台入口和 CLI 内嵌入口核对了共同装配。权限管理命令拒绝普通用户，并允许主人添加管理员。定时插件重载等待在途发送时，权限插件的命令仍可匹配。重载完毕后，定时插件按新配置禁用目标命令。 [前台验收](../tests/test_architecture_a02_foreground.py) · [CLI 与重载验收](../tests/test_architecture_a02_cli.py)
- A03c。单工作线程验收中，模拟时钟让第二条事件等待 2 秒。分段日志记录 `queue=2.000s`，分段的 `total` 包含排队和处理时间，单独的处理日志只记录管线耗时。首条事件占用工作线程时，NapCat RPC 回包已由接收循环交给等待方。 [排队与回包回归](../tests/test_websocket_api_transport.py)
- A03d。普通群消息带未缓存的引用和 @ 时，路由与日志均正常，NapCat 请求次数为零。日志显示引用 ID，并在没有显示名时使用 QQ 号。AI 对话和独立生图只在构造输入时查询需要的引用，保留图片顺序、会话校验和缺失提示。 [普通消息回归](../tests/test_message_report_fast_path.py) · [AI 输入回归](../tests/test_ai_talk_foundation.py) · [生图输入回归](../tests/test_gpt_image_gif.py)

在项目目录运行以下命令。使用临时 SQLite、模拟 NapCat 和模拟模型的 9 项定向用例通过，64 项静态功能声明检查通过。

```powershell
$a03Cases = @(
    'tests.test_raw_event_fast_path.RawEventFastPathTests.test_adapter_preserves_command_scope_and_access'
    'tests.test_architecture_a02_cli'
    'tests.test_architecture_a02_foreground'
    'tests.test_websocket_api_transport.WebSocketReceiveLoopTests.test_event_queue_is_logged_while_rpc_bypasses_the_busy_worker'
    'tests.test_message_report_fast_path.MessageReportFastPathTests.test_group_reply_routes_and_logs_without_napcat_requests'
    'tests.test_ai_talk_foundation.AiTalkFoundationTests.test_native_images_keep_order_ownership_and_followup_content'
    'tests.test_ai_talk_foundation.AiTalkFoundationTests.test_missing_reply_keeps_current_body_and_marks_missing'
    'tests.test_gpt_image_gif.GifCommandTests.test_reply_and_attached_images_keep_order_and_source'
    'tests.test_gpt_image_gif.GifCommandTests.test_text_only_and_unreadable_reply_with_attachments'
)
uv run --no-sync python -X utf8 -B -m unittest @a03Cases
uv run --no-sync robot-cli --check-build
```

## A04 统一耗时任务的运行方式

### A04a 接入应用持有的执行器

依赖 `A02e`、`A03c`。让后台执行器持有独立于事件路由的线程资源，先实现提交、跟踪运行中任务、接收取消和停止接单。容量已满时把结果返回给业务入口，由业务入口复用现有的忙碌提示。下游 I/O 继续使用已有 `bounded_call` 和模型超时。业务并发限制、计次与错误处理由对应插件负责。

验收时可模拟一个运行任务和一个被拒绝的请求。应用停止后拒绝新的任务，已接收任务能够完成或按原有语义停止。 [现有限时 I/O](../robot_core/foundation/bounded_io.py)

### A04b 将 AI 和生图共用的输入移入共享模块

依赖 `A03d`。将两个入口同时使用的消息来源和图片设置迁到现有 `plugins/_shared/ai_media`。对话的提问、历史和会话设置留在对话模块。保留现有来源去重规则以及对话与独立生图各自的限制。

验收时两个入口可分别构造，共享的引用图片与附件顺序一致。 [生图依赖](../plugins/gpt_image/features/gpt_image.py) · [设置读取](../plugins/ai_talk/settings/runtime.py)

### A04c 迁移 AI 对话执行

依赖 `A04a`、`A04b`。用应用执行器替换 AI 对话入口自行启动的工作线程。仍由 AI 模块管理会话占用、停止命令、历史和计次事务，以及投递的成功、失败或未知状态。

验收时复用现有用例核对同一 QQ 号只有一轮运行、停止后可以重新发起、一次结果只结算一次。 [对话入口](../plugins/ai_talk/features/ai_talk.py) · [结算事务](../robot_core/persistence/repositories/ai.py) · [AI 执行回归](../tests/test_ai_talk_r3.py)

### A04d 迁移独立生图和图片重发

依赖 `A04c`。将独立生图以及两个入口的图片重发改为提交给同一执行器。图片缓存、引用、编辑输入顺序、额度和回执仍由既有服务管理。

验收时模拟一次生图和一次重发，核对同一保存结果可重发，重发不会再次生成或扣次数。 [生图命令](../plugins/gpt_image/features/gpt_image.py) · [图像回归](../tests/test_ai_talk_r4.py) · [GIF 回归](../tests/test_gpt_image_gif.py)

### A04e 将到期发送接入执行器

依赖 `A04a`、`A02e`。调度模块继续决定何时到期，实际发送使用运行时执行器。任务完成后由调度器更新执行次数和下次执行时间。保持既有的单次任务执行顺序、暂停和取消语义。

验收时挂起一条正在发送的任务，确认它在运行期间不会重复提交。完成后只增加一次执行次数，重载恢复时读取的是最终保存的状态。 [定时任务执行](../plugins/scheduler/services/task_scheduler.py)

### A04 本地验收

- AI 对话、独立生图、两处图片重发和到期发送共用每个 Bot 持有的后台执行器。单工作线程用例核对了满载拒绝、协作取消及停止接单后的任务收尾。 [执行器回归](../tests/test_architecture_a04_background.py)
- 使用模拟模型和临时 SQLite 核对了停止后重新发起对话、计次只结算一次、投递失败与未知状态分别保存，以及引用图片和附件的顺序。PNG 和 GIF 重发复用已保存的结果和既有结算。 [AI 回归](../tests/test_ai_talk_r3.py) · [生图回归](../tests/test_ai_talk_r4.py) · [GIF 回归](../tests/test_gpt_image_gif.py)
- 后台执行器满载时，调度器按到期顺序重试。发送收尾后立即保存执行次数和下次执行时间。模拟 NapCat 在停机开始后返回的回执仍可送达后台任务，重载读取保存后的快照。11 项定向回归和 64 项静态功能声明检查通过。 [停机回归](../tests/test_architecture_a02_foreground.py) · [重载回归](../tests/test_architecture_a02_cli.py)

## A05 收拢管理入口与迁移其他模块

### A05a 让插件管理走应用服务

依赖 `A01e`、`A02c`。将终端插件启停、重载和状态查询接到同一个管理服务，继续复用现有配置和运行结果字段。需要在 Bot 停止时保存的请求继续存入 SQLite，等 Bot 启动后处理。

验收时修改配置并查看运行结果，界面能区分用户请求和 Bot 实际应用。离线设置在启动后生效。 [插件状态](../robot_core/persistence/repositories/plugins/state.py) · [终端插件表](../robot_terminal/services/table_service/plugin_state.py)

### A05b 迁移一个内容插件

依赖 `A03d`、`A04a`。选 B 站链接处理作为下一项试点。将其 Reply 和数据依赖从装配入口传入。根据 `A03c` 的记录把实际占用事件线程的下载或处理交给后台执行器，该插件的链接识别和回复方式继续由媒体模块维护。

验收时用模拟下载和回复核对原有链接触发与发送结果，普通命令仍能在下载期间处理。 [B 站链路](../plugins/media/bilibili/video.py) · [B 站回归](../tests/test_bilibili_video.py)

### A05c 清理已迁移模块的旧调用路径

依赖 `A04e`、`A05a`、`A05b`。按引用搜索清理调度、AI、生图和 B 站试点中已无调用者的全局入口和转发层。未迁移插件继续按当前 manifest 标识运行，后续按一个插件或一组真实共同能力逐次迁移。目录位置随代码归属调整。

验收时能从每个迁移入口直接追到业务服务。检索已完成迁移的模块，确认生效的是新调用路径，相关插件仍可发现和加载。

### A05d 按需接入独立客户端的状态查询

依赖 `A01d`、`A05a`。当部署需要关闭终端后 Bot 仍常驻，并且需要再次打开终端管理在线实例时，为管理服务提供本机通信入口。先实现 Bot 状态和插件状态查询，沿用当前终端展示。

选做本步时，用关闭并重开终端的过程验证仍能查询同一运行实例。日常使用单个交互 CLI 的部署可以完成进程内交付。

### A05e 接入独立客户端的管理动作

依赖 `A05d`、`A02d`。把已有插件启停、重载和调度操作接到本机通信入口，管理服务直接复用相同的业务方法和结果格式。本步与 A05d 同为独立管理客户端的选做工作。

验收时从重新打开的终端暂停一条在线任务并请求一次插件重载，校验两项请求的返回值和服务实际状态。

### A05 本地验收

- A05a。插件表和小功能表通过同一个应用服务查询状态、保存启停配置及重载请求。用临时 SQLite 核对了离线禁用在启动加载时生效、重新启用后处理待重载请求，以及小功能重载前后配置与运行结果的变化。 [管理服务](../robot_core/application/plugin_admin.py) · [终端与运行期回归](../tests/test_architecture_a05_plugin_admin.py)
- A05b。B 站普通链接和 QQ 分享卡片使用装配时传入的 Reply、存储和后台执行器。在单事件线程模拟下载挂起期间，`/ping` 仍能处理。下载完成后，群合并转发包含视频段，临时文件完成清理。 [B 站回归](../tests/test_bilibili_video.py)
- A05c。清理了调度的旧文件参数及闲置入口、AI 会话初始化与生图的旧转发路径。调度、AI 对话、独立生图和媒体插件在临时库中均可发现和加载，注册标识与清单一致。22 项定向用例和 64 项静态功能声明检查通过。

本轮采用单进程 CLI 交付方式。A05d 和 A05e 是独立管理客户端的选做项。

## A06 验收、上线与回退

A06a 集成验收和 A06b 回退演练已通过。A06c 已执行本地预检并验证一致性备份命令。当前配置的 NapCat 连接不可用，实际切换和授权投递待目标环境核验。 [A06 交付记录](robot_architecture_a06_delivery.md)

### A06a 执行有代表性的集成验收

依赖 `A05c`。使用临时 SQLite 和受控 NapCat 检查下表。复用已经通过的定向回归，跨模块接入后重点验证联动行为。

| 验收场景 | 通过条件 |
| --- | --- |
| 独立运行、CLI 启停、构建检查 | 两个运行入口行为一致，构建检查只读取声明，停机完成资源收尾。 |
| 旧快照恢复、调度控制、插件重载 | 任务 ID、目标、状态和下次执行时间正确，重载后仅一个调度实例。 |
| 普通消息、引用消息、RPC 回包 | 匹配和权限保持预期，需要原文的功能能读取引用，慢任务期间回包可达。 |
| AI 对话、生图、取消和重发 | 同一来源事件去重，计次与最终投递可分别核对，停止和重发符合现有规则。 |
| 终端管理 | 插件期望配置、挂起请求和运行结果各自清晰，已接入的业务操作与 QQ 入口一致。 |

根据改动范围选择现有 `tests.test_websocket_api_transport`、`tests.test_command_router_index`、`tests.test_plugin_regressions`、`tests.test_tui_table_selection`、`tests.test_ai_talk_r3`、`tests.test_ai_talk_r4` 和 `tests.test_gpt_image_gif` 中的相关用例。用 `uv run --no-sync python -X utf8 -B -m unittest` 调用选中的用例。

### A06b 演练回退

依赖 `A06a`。先在临时库验证 `A02e` 的回退提交能读当前快照，再记录停新实例、切回旧代码、启动旧入口的顺序。保留新运行期间写入的数据。如果后续需要修改不兼容的数据库格式，单独设计迁移和数据回退流程。

验收时用临时库在新版本写入一项工作结果，再用回退版本读出并核对它。

### A06c 在目标部署环境核对运行

依赖 `A06b`。记录运行入口、部署版本和回退提交。切换版本前停止旧实例并取得 SQLite 一致性备份。使用新版本核对连接、状态、现有任务和一次授权的测试投递。若采用独立客户端，还需核对 A05d 和 A05e 中对应的断开、重连和管理场景。

每次交付按步骤编号记录 Git 提交、验证方式和结果。上线后记录实际连接、任务和投递情况。真实 NapCat 或模型检查以可用的测试环境为准，模拟检查保留对应证据。
