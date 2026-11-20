# Robot 架构 A06 交付记录

2026-11-21 的本地验收在 `f5525e1` 和当时工作区中的 A04、A05 改动上进行。回退使用 A02e 记录的提交 `1cd800d`。目标环境的部署版本在实际切换时填写。

## A06a 集成验收

两批定向回归共 18 个用例通过。`uv run --no-sync robot-cli --check-build` 退出码为 0，检查了 64 项静态功能声明。前台入口使用模拟 WebSocket 和应用停机回调，CLI 使用替代运行器。调度及管理用例使用临时 SQLite，AI 用例使用模拟 Reply 和模型。

| 验收场景 | 实测结果 |
| --- | --- |
| 前台运行、CLI 启停、构建检查 | 前台退出前等到在途调度的 WebSocket 回包并保存执行结果。CLI 重启后恢复同一调度快照。构建入口直接校验静态声明。 [前台](../tests/test_architecture_a02_foreground.py) · [CLI](../tests/test_architecture_a02_cli.py) · [构建入口](../robot_terminal/cli/app/entrypoint.py) |
| 旧快照恢复、调度控制、插件重载 | 任务 ID、发送目标、暂停状态和未到期的执行时间正确恢复。终端暂停后 QQ 查询返回同一状态。重载等旧发送结束，新实例读到一次已完成结果，旧命令无法再写快照。执行器满载时按原顺序重试。 [旧快照](../tests/test_architecture_a00_baseline.py) · [CLI 与重载](../tests/test_architecture_a02_cli.py) · [调度队列](../tests/test_plugin_regressions.py) |
| 普通消息、引用消息、RPC 回包 | 群聊、私聊、通知和白名单按预期路由。普通群聊引用无需查询 NapCat，生图需要原图时读取引用并保留图片顺序。事件线程繁忙和插件同步挂起时仍能接收 RPC 回包。 [事件与权限](../tests/test_raw_event_fast_path.py) · [群聊引用](../tests/test_message_report_fast_path.py) · [生图引用](../tests/test_gpt_image_gif.py#L168) · [RPC](../tests/test_websocket_api_transport.py#L243) |
| AI 对话、生图、取消和重发 | 同一来源事件去重。模型结果和计次可以与投递失败或未确认分别核对。停止后可开始新一轮，迟到生图留存并按规则计次。两个入口的重发均复用结果，GIF 也可原样重发。 [对话](../tests/test_ai_talk_r3.py) · [生图](../tests/test_ai_talk_r4.py) · [GIF 重发](../tests/test_gpt_image_gif.py#L238) |
| 终端管理 | 同一个应用服务返回期望配置、挂起的重载请求和运行结果。管理表刷新后详情仍对应选中行。 [插件管理](../tests/test_architecture_a05_plugin_admin.py) · [终端详情](../tests/test_tui_table_selection.py#L109) |

本轮用例可以在仓库根目录按下面两批运行。

```powershell
$robotA06RuntimeTests = @(
    'tests.test_architecture_a00_baseline.ArchitectureA00BaselineTests.test_legacy_scheduler_snapshot_restores_with_isolated_storage_and_delivery'
    'tests.test_architecture_a02_foreground.ArchitectureA02ForegroundTests.test_foreground_commands_and_due_delivery_persist_legacy_task'
    'tests.test_architecture_a02_cli.ArchitectureA02CliTests.test_cli_manages_old_tasks_and_reload_waits_for_delivery'
    'tests.test_architecture_a05_plugin_admin.ArchitectureA05PluginAdminTests.test_terminal_requests_survive_startup_and_show_runtime_results'
    'tests.test_websocket_api_transport.WebSocketReceiveLoopTests.test_event_queue_is_logged_while_rpc_bypasses_the_busy_worker'
    'tests.test_websocket_api_transport.WebSocketReceiveLoopTests.test_api_response_is_handled_during_plugin_sync'
    'tests.test_command_router_index.CommandRouterIndexTests.test_message_candidates_include_regex_and_at_types'
    'tests.test_raw_event_fast_path.RawEventFastPathTests.test_adapter_preserves_command_scope_and_access'
    'tests.test_message_report_fast_path.MessageReportFastPathTests.test_group_reply_routes_and_logs_without_napcat_requests'
    'tests.test_plugin_regressions.PluginRegressionTests.test_due_tasks_retry_in_order_when_executor_is_full'
    'tests.test_tui_table_selection.TableRefreshStateUpdaterTests.test_detail_tracks_preserved_cursor'
)
uv run --no-sync python -X utf8 -B -m unittest -v @robotA06RuntimeTests

$robotA06AiTests = @(
    'tests.test_ai_talk_r3.ExecutorTests.test_stop_closes_all_registered_pairs_and_new_request_runs_before_old_io_finishes'
    'tests.test_ai_talk_r3.ExecutorTests.test_delivery_failure_and_unknown_are_saved_separately_without_regeneration'
    'tests.test_ai_talk_r4.ImageGenerationTests.test_text_generation_reuses_duplicate_and_returns_native_image_to_followup'
    'tests.test_ai_talk_r4.ImageGenerationTests.test_failed_delivery_reuses_saved_result_without_credentials_or_extra_charge'
    'tests.test_ai_talk_r4.ImageGenerationTests.test_cancelled_generation_saves_late_result_without_restoring_cleared_history'
    'tests.test_gpt_image_gif.GifCommandTests.test_reply_and_attached_images_keep_order_and_source'
    'tests.test_gpt_image_gif.GifCommandTests.test_gif_is_saved_and_resent_without_another_generation'
)
uv run --no-sync python -X utf8 -B -m unittest -v @robotA06AiTests
```

## A06b 回退演练

回退演练通过。先在临时 SQLite 导入 A00b 的快照，通过当前调度插件的启动钩子恢复任务。将模拟时钟推进到 `1700000010.25`，后台执行器对任务 3 投递一次。停机前，独立数据库连接读到了 `COMPLETED` 和执行次数 1。 [旧快照](../tests/fixtures/scheduler_legacy_snapshot.py) · [调度入口](../plugins/scheduler/main.py)

停止当前实例后，用 `git worktree add --detach` 隔离检出 `1cd800db762e3bc204bada3eb94b00a52b0b6d55`。在旧工作目录启动独立 Python 进程，核对提交和模块来源，通过旧版调度插件恢复同一库。检查 `TaskScheduler.list_tasks()`、任务的发送参数和 SQLite 的 `scheduled_state` 快照。`next_id` 保持 73，已完成任务没有重发。

| 任务 ID | 样本发送目标 | 状态 / 执行次数 | 新版落库的下次执行时间 | 旧版恢复后的下次执行时间 |
| --- | --- | --- | ---: | ---: |
| 3 | `to_user / 101` | `COMPLETED / 1` | 1700000010.25 | 1700000040.25 |
| 8 | `to_group / 201` | `ACTIVE / 0` | 1700000020.0 | 1700000020.0 |
| 15 | `to_users / 102, 103` | `ACTIVE / 2` | 1700000045.0 | 1700000045.0 |
| 24 | `to_groups / 202, 203` | `ACTIVE / 0` | 1700000060.0 | 1700000060.0 |
| 41 | `to_user / 104` | `PAUSED / 0` | 1700000005.0 | 1700000055.25 |

旧版保留未到期的时间，按既有规则重算已到期的间隔时间。任务 3 和 41 均未入队。旧版停机后保存了两项重算的时间。在新版停机后和旧版启动后分别读取原始 SQLite 快照，SHA-256 均为 `adfcb8781fef9591e7b0035babc309f991e7062d5a33ece148049bb3a49ee351`。

## A06c 上线与回退

本地预检以只读方式打开当前配置的 SQLite。`scheduled_state` 表存在，未查到存量任务。NapCat 的 `get_status` 请求连接失败，HTTP 和 WebSocket 端口探测均超时。部署切换和授权测试投递待在可连接的目标环境执行。

本次交付采用单进程 CLI。实际切换时记录部署目录、运行入口、切换前后的提交和时间、备份位置、连接状态、任务核对结果及测试投递回执。回退版本使用 A06b 验证的 A02e 提交。

1. 在部署环境确认当前运行入口，用 `git rev-parse HEAD` 记录提交，并记录存量任务供切换后核对。准备候选提交，执行 `uv sync --locked` 和 `uv run --no-sync robot-cli --check-build`。在启动新版本前确认配置指向当前运行库。跨目录部署可用绝对路径设置 `ROBOT_STORAGE_DATABASE`。
2. 在 `robot>` 运行 `bot stop` 和 `bot status`，等 Bot 停止后输入 `exit`。如果使用前台入口，按 Ctrl+C 并等待进程退出。随后按下方命令备份同一个数据库，确认 `quick_check` 成功。
3. 部署候选提交，通过 `uv run --no-sync robot-cli` 打开管理终端并执行 `bot start`。前台部署沿用 `uv run --no-sync robot run`。检查 WebSocket 已连接。CLI 用 `bot status` 核对运行状态，用 `scheduler` 核对任务 ID、状态、执行次数和活动任务的下次执行时间。前台模式从运行库只读核对 `scheduled_state` 的 `tasks` 快照。对照切换前的记录核对存量任务，并考虑停机期间的到期情况。
4. 在已获授权的 QQ 私聊里由管理员发送一次 `#测试`。核对管理员实际收到一次 `收到了测试消息！`，并记录允许留档的回执。 [测试命令](../plugins/core_basic/features/test.py)

停机后，在当前部署目录运行以下 PowerShell 片段。将目标设为备份目录中的新文件。SQLite 备份 API 会取得包含已提交 WAL 内容的一致快照。

```powershell
$robotBackupPath = 'D:\robot-backups\robot-before-a06.sqlite3'
@'
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from robot_core.configuration.config import Config

source = Config().database_path.resolve(strict=True)
backup = Path(sys.argv[1]).resolve()
if backup.exists():
    raise SystemExit("Backup path already exists")

with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as live:
    with closing(sqlite3.connect(backup)) as saved:
        live.backup(saved)
        if saved.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise SystemExit("Backup failed quick_check")

print("SQLite backup verified")
'@ | uv run --no-sync python -X utf8 -B - $robotBackupPath
```

上述命令已在临时 WAL 库验证。备份通过 `quick_check`，且能读回尚在 WAL 中的已提交记录。

需要回退时，先按相同方式停止新实例，备份切换后的库，再切到 `1cd800d` 并启动原入口。旧版本沿用切换后的同一运行库，以保留新版本已经写入的结果。上线前的备份留档。启动后再核对连接与任务状态。如果今后有不兼容的数据库变更，另行设计迁移和数据回退。
