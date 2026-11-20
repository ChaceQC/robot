from __future__ import annotations

import asyncio
import json
import threading
import time
import unittest
from contextlib import asynccontextmanager, closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from plugins.scheduler.services import task_models, task_scheduler
from robot_core.application import entrypoint, factory
from robot_core.configuration.config import Config
from robot_core.configuration.store import ConfigStore
from robot_core.observability import logger
from robot_core.persistence.storage import SQLiteStorage
from robot_core.plugins.discovery.service import PluginDiscoveryService
from robot_core.websocket.runtime import WebSocketRuntime
from robot_napcat.api.client import NapCatClient
from robot_napcat.reply import Reply
from tests.fixtures.scheduler_legacy_snapshot import LEGACY_SCHEDULER_SNAPSHOT


class ArchitectureA02ForegroundTests(unittest.TestCase):
    def test_foreground_commands_and_due_delivery_persist_legacy_task(self) -> None:
        directory = Path(self.enterContext(TemporaryDirectory()))
        database_path = directory / "robot.sqlite3"
        with closing(SQLiteStorage(database_path)) as storage:
            storage.save_scheduler_state(LEGACY_SCHEDULER_SNAPSHOT)

        config = Config(ConfigStore(directory / "robot.ini", environ={
            "ROBOT_STORAGE_DATABASE": str(database_path),
            "ROBOT_BOT_SELF_ID": "100",
            "ROBOT_OWNER_ID": "900",
        }))
        self.enterContext(patch.object(factory, "Config", return_value=config))
        self.enterContext(patch.object(logger, "configure"))
        http = self.enterContext(patch.object(NapCatClient, "_request_http", side_effect=AssertionError("unexpected HTTP request")))
        self.enterContext(patch.object(
            PluginDiscoveryService, "discover", autospec=True,
            side_effect=lambda service, root: ([service.manifest_reader.read(Path(root) / "scheduler")], []),
        ))
        clock = Mock(return_value=1_700_000_000.0)
        scheduler_time = SimpleNamespace(time=clock, sleep=time.sleep)
        self.enterContext(patch.object(task_models, "time", scheduler_time))
        self.enterContext(patch.object(task_scheduler, "time", scheduler_time))

        receipts = []
        send_private_msg = Reply.send_private_msg

        def record_delivery(reply, user_id, messages):
            receipt = send_private_msg(reply, user_id, messages)
            if user_id == "101":
                receipts.append(receipt)
            return receipt

        self.enterContext(patch.object(Reply, "send_private_msg", record_delivery))

        # Capture the application's stop callback while running the actual WebSocket runtime.
        run = WebSocketRuntime.run
        stop = None
        stopping = threading.Event()

        def run_runtime(runtime, stop_application):
            nonlocal stop
            stop = stop_application
            stop_dispatch = runtime.stop_dispatch

            def signal_stop():
                stop_dispatch()
                stopping.set()

            with patch.object(runtime, "stop_dispatch", signal_stop):
                run(runtime, stop_application)

        napcat_task = None

        @asynccontextmanager
        async def connect(_url, **_kwargs):
            nonlocal napcat_task
            incoming = asyncio.Queue()
            outgoing = asyncio.Queue()
            incoming.put_nowait('{"status":"ok"}')

            async def send(raw_request):
                request = json.loads(raw_request)
                outgoing.put_nowait(request)
                if request["params"].get("user_id") == "101":
                    self.assertTrue(await asyncio.to_thread(stopping.wait, 3))
                incoming.put_nowait(json.dumps({
                    "status": "ok", "retcode": 0, "echo": request["echo"], "data": {"message_id": 9001},
                }))

            async def exchange():
                try:
                    commands = (
                        ("查看任务详细 3", "状态: ACTIVE"),
                        ("暂停 3", "操作成功！"),
                        ("查看任务详细 3", "状态: PAUSED"),
                        ("恢复 3", "操作成功！"),
                    )
                    for message_id, (command, expected) in enumerate(commands, 1):
                        content = f"#定时消息 {command}"
                        incoming.put_nowait(json.dumps({
                            "post_type": "message", "message_type": "private", "sub_type": "friend",
                            "self_id": 100, "user_id": 900, "message_id": message_id,
                            "sender": {"user_id": 900, "nickname": "测试号"},
                            "message": [{"type": "text", "data": {"text": content}}],
                            "raw_message": content,
                        }))
                        response = await asyncio.wait_for(outgoing.get(), timeout=5)
                        self.assertEqual(response["action"], "send_private_msg")
                        self.assertEqual(response["params"]["user_id"], "900")
                        self.assertIn(expected, response["params"]["message"][0]["data"]["text"])

                    clock.return_value += 2
                    delivery = await asyncio.wait_for(outgoing.get(), timeout=5)
                    self.assertEqual(delivery["action"], "send_private_msg")
                    self.assertEqual(delivery["params"], {
                        "user_id": "101", "message": [{"type": "text", "data": {"text": "单人样本"}}],
                    })
                    clock.return_value += 30
                finally:
                    await asyncio.to_thread(stop)
                self.assertTrue(outgoing.empty())

            napcat_task = asyncio.create_task(exchange())
            try:
                yield SimpleNamespace(recv=incoming.get, send=send, close=AsyncMock())
            finally:
                await asyncio.wait((napcat_task,))

        self.enterContext(patch.object(WebSocketRuntime, "run", run_runtime))
        self.enterContext(patch("robot_core.websocket.runtime.websockets.connect", connect))
        entrypoint.main(["run"])

        self.assertIsNotNone(napcat_task)
        napcat_task.result()
        http.assert_not_called()
        self.assertEqual(receipts, ["9001"])
        with closing(SQLiteStorage(database_path)) as storage:
            next_id, *tasks = storage.load_scheduler_state()
        self.assertEqual(next_id, LEGACY_SCHEDULER_SNAPSHOT[0])
        self.assertEqual(
            {task["task_id"]: task["function_name"] for task in tasks},
            {task["task_id"]: task["function_name"] for task in LEGACY_SCHEDULER_SNAPSHOT[1:]},
        )
        target = next(task for task in tasks if task["task_id"] == 3)
        self.assertEqual((target["status"], target["executions"]), (task_models.TaskStatus.COMPLETED.value, 1))
