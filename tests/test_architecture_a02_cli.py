from __future__ import annotations

import asyncio
import json
import sys
import threading
import unittest
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, patch

from rich.console import Console
from textual.widgets import DataTable

from robot_core.application.factory import BotServiceFactory
from robot_core.application.services import BotPluginCoordinator
from robot_core.configuration.config import Config
from robot_core.configuration.store import ConfigStore
from robot_core.foundation.paths import PLUGIN_DIR
from robot_core.plugins.discovery.manifest import PluginManifestReader
from robot_core.plugins.discovery.service import PluginDiscoveryService
from robot_napcat.message import Message
from robot_napcat.reply import Reply
from robot_terminal.cli.app.shell import RobotShell
from robot_terminal.tui.scheduler import SchedulerTui
from tests.fixtures.scheduler_legacy_snapshot import LEGACY_SCHEDULER_SNAPSHOT


class ArchitectureA02CliTests(unittest.TestCase):
    def test_cli_restart_reads_updated_plugin_submodule(self) -> None:
        root = Path(self.enterContext(TemporaryDirectory()))
        plugin_dir = root / "restart_fixture_plugins"
        plugin = plugin_dir / "sample"
        plugin.mkdir(parents=True)
        (plugin_dir / "__init__.py").write_text("", encoding="utf-8")
        (plugin / "__init__.py").write_text("", encoding="utf-8")
        (plugin / "plugin.json").write_text('{"name": "sample"}', encoding="utf-8")
        (plugin / "main.py").write_text(
            'from restart_fixture_plugins.sample import feature\n'
            'def setup(context):\n'
            '    context.command(context.CmdType.text, feature.handle, "#sample")\n',
            encoding="utf-8",
        )
        feature = plugin / "feature.py"
        feature.write_text('def handle(message): return "before"\n', encoding="utf-8")
        self.enterContext(patch.dict(sys.modules))
        self.enterContext(patch.object(sys, "path", [str(root), *sys.path]))
        factory = BotServiceFactory(Config(ConfigStore(root / "absent.ini", environ={
            "ROBOT_STORAGE_DATABASE": str(root / "robot.db"),
            "ROBOT_PLUGINS_DIRECTORY": str(plugin_dir),
        })))
        ready = threading.Event()

        def runtime(*_args, **_kwargs):
            stopped = threading.Event()

            def run(_stop_application):
                ready.set()
                stopped.wait()

            return Mock(run=run, stop=stopped.set)

        self.enterContext(patch.object(factory, "create_websocket_runtime", side_effect=runtime))
        self.enterContext(patch("robot_terminal.cli_core.bot_lifecycle.BotServiceFactory", return_value=factory))
        self.enterContext(patch("robot_core.application.bot.logger.configure"))
        self.enterContext(patch("robot_terminal.cli.app.shell.BASE_DIR", root))
        self.enterContext(patch("robot_terminal.cli.app.shell.console", Console(file=StringIO())))
        shell = RobotShell()
        self.addCleanup(shell.shutdown)

        shell.handle("bot start")
        self.assertTrue(ready.wait(3))
        [command] = shell.bot_controller.bot.command_router.entries
        self.assertEqual(command.handler(None), "before")

        feature.write_text('def handle(message): return "after restart"\n', encoding="utf-8")
        ready.clear()
        shell.handle("bot restart")
        self.assertTrue(ready.wait(3))
        [command] = shell.bot_controller.bot.command_router.entries
        self.assertEqual(command.handler(None), "after restart")

    def test_cli_manages_old_tasks_and_reload_waits_for_delivery(self):
        root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(sys.modules))
        config = Config(ConfigStore(root / "absent.ini", environ={
            "ROBOT_STORAGE_DATABASE": str(root / "scheduler.db"),
            "ROBOT_PLUGINS_DIRECTORY": str(PLUGIN_DIR),
            "ROBOT_OWNER_ID": "9001",
        }))
        factory = BotServiceFactory(config)
        ready = threading.Event()

        def runtime(*_args, **_kwargs):
            finished = threading.Event()

            def run(_stop_application):
                ready.set()
                finished.wait()

            return Mock(run=run, stop=finished.set)

        self.enterContext(patch.object(factory, "create_websocket_runtime", side_effect=runtime))
        self.enterContext(patch("robot_terminal.cli_core.bot_lifecycle.BotServiceFactory", return_value=factory))
        self.enterContext(patch("robot_core.application.bot.logger.configure"))
        self.enterContext(patch("robot_terminal.cli.app.shell.BASE_DIR", root))
        console = Console(file=StringIO(), width=120)
        self.enterContext(patch("robot_terminal.cli.app.shell.console", console))
        reader = PluginManifestReader()
        plugins = [reader.read(PLUGIN_DIR / name) for name in ("scheduler", "core_permissions")]
        self.enterContext(patch.object(PluginDiscoveryService, "discover", return_value=(plugins, [])))
        self.enterContext(patch.object(BotPluginCoordinator, "_sync_loop", return_value=None))

        clock = Mock(return_value=1_700_000_000.0)
        self.enterContext(patch("time.time", clock))
        send = self.enterContext(patch.object(Reply, "send_private_msg"))

        shell = RobotShell()
        self.addCleanup(shell.shutdown)
        storage = shell.db.storage
        storage.save_scheduler_state(LEGACY_SCHEDULER_SNAPSHOT[:3])
        views = []
        self.enterContext(patch.object(SchedulerTui, "run", autospec=True, side_effect=views.append))

        async def work_with_rows(*actions):
            async with views.pop().run_test(size=(100, 24)) as pilot:
                table = pilot.app.query_one(DataTable)
                self.assertEqual(table.row_count, 2)
                for row, key in actions:
                    await pilot.click(DataTable, offset=(1, row + 1))
                    await pilot.press(key)

        def qq(handler, text):
            handler(SimpleNamespace(
                messages=[{"type": "text", "data": {"text": f"#定时消息 {text}"}}],
                is_group=False,
                user_id="9001",
            ))

        def private_event(text, user_id=9001):
            return {
                "post_type": "message", "message_type": "private", "self_id": 9000, "user_id": user_id,
                "message": [{"type": "text", "data": {"text": text}}],
            }

        shell.handle("bot start")
        self.assertTrue(ready.wait(3))
        shell.handle("scheduler")
        asyncio.run(work_with_rows((0, "p")))
        self.assertEqual(storage.load_scheduler_state()[1]["status"], 2)

        bot = shell.bot_controller.bot
        router = bot.command_router
        send.reset_mock()
        bot.process_pipeline(json.dumps(private_event("#添加管理员 202", 101)))
        send.assert_not_called()
        bot.process_pipeline(json.dumps(private_event("#添加管理员 202")))
        send.assert_called_once_with("9001", [("text", "添加成功！")])
        self.assertEqual(storage.permissions("admin"), {"202"})

        scheduler_event = Message(private_event("#定时消息"), log_raw=False)
        [command] = router.match(scheduler_event)
        self.assertEqual(command.trigger, "#定时消息")
        qq(command.handler, "查看任务列表")
        self.assertIn("ID: 3 | 每隔 30 秒 | 状态: PAUSED", send.call_args.kwargs["messages"][0][1])

        ready.clear()
        shell.handle("bot restart")
        self.assertTrue(ready.wait(3))
        bot = shell.bot_controller.bot
        router = bot.command_router
        admin = bot.scheduler_admin
        self.assertEqual([(row.status, row.next_run) for row in admin.list_tasks()], [
            ("PAUSED", 1_700_000_010.25), ("ACTIVE", 1_700_000_020.0),
        ])
        shell.handle("scheduler")
        asyncio.run(work_with_rows((0, "u"), (1, "d")))
        self.assertEqual([(row.task_id, row.status, row.next_run) for row in admin.list_tasks()], [
            (3, "ACTIVE", 1_700_000_001.0),
        ])

        sending = threading.Event()
        release = threading.Event()

        def hold_delivery(**_kwargs):
            sending.set()
            release.wait(5)

        send.reset_mock()
        send.side_effect = hold_delivery
        old = admin.scheduler
        [command] = router.match(scheduler_event)
        old_handler = command.handler
        clock.return_value = 1_700_000_030.0
        reload_worker = threading.Thread(target=bot.plugin_manager.sync_runtime, daemon=True)
        try:
            self.assertTrue(sending.wait(3))
            storage.set_plugin_feature_enabled("scheduler", "scheduler", False)
            reload_worker.start()
            self.assertTrue(old._stop_event.wait(3))
            menu = Message(private_event("#功能菜单"), log_raw=False)
            self.assertEqual([entry.plugin for entry in router.match(menu)], ["core_permissions"])
            self.assertIsNone(admin.list_tasks())
            self.assertEqual(storage.load_scheduler_state()[1]["executions"], 0)
        finally:
            release.set()
            if reload_worker.ident is not None:
                reload_worker.join(3)
        self.assertFalse(reload_worker.is_alive())
        self.assertIsNot(admin.scheduler, old)
        self.assertEqual(router.match(scheduler_event), [])
        self.assertEqual(storage.get_plugin_feature_state("scheduler", "scheduler")["last_status"], "disabled")
        [task] = admin.list_tasks()
        self.assertEqual((task.task_id, task.status, task.executions), (3, "COMPLETED", 1))
        send.assert_called_once_with(user_id="101", messages=[("text", "单人样本")])

        send.side_effect = None
        snapshot = storage.load_scheduler_state()
        qq(old_handler, "添加 1 1 60 1 103 重载前接收的命令")
        self.assertEqual(send.call_args.kwargs["messages"], [("text", "命令错误！")])
        self.assertEqual(storage.load_scheduler_state(), snapshot)

        shell.handle("bot stop")
        self.assertIsNone(shell.bot_controller.get_scheduler_admin())
        self.assertEqual([row["key"] for row in shell.db.list_rows("scheduled_state")], ["tasks"])
        next_id, saved = storage.load_scheduler_state()
        self.assertEqual((next_id, saved["task_id"], saved["executions"]), (73, 3, 1))
