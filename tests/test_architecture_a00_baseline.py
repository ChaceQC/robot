from __future__ import annotations

import sched
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from plugins.scheduler.services import task_models
from plugins.scheduler.services.task_scheduler import TaskScheduler
from robot_core.application.background import BackgroundExecutor
from robot_core.persistence.storage import SQLiteStorage
from tests.fixtures.scheduler_legacy_snapshot import LEGACY_SCHEDULER_SNAPSHOT


class ArchitectureA00BaselineTests(unittest.TestCase):
    def test_legacy_scheduler_snapshot_restores_with_isolated_storage_and_delivery(self):
        directory = Path(self.enterContext(TemporaryDirectory()))
        database_path = directory / "scheduler.db"
        with closing(SQLiteStorage(database_path)) as writer:
            writer.save_scheduler_state(LEGACY_SCHEDULER_SNAPSHOT)

        storage = self.enterContext(closing(SQLiteStorage(database_path)))
        other_storage = self.enterContext(closing(SQLiteStorage(directory / "other.db")))
        clock = Mock(return_value=1_700_000_000.0)
        self.enterContext(patch.object(task_models, "time", SimpleNamespace(time=clock)))
        reply = Mock()
        other_reply = Mock()

        executor = BackgroundExecutor(max_workers=4)
        self.addCleanup(executor.shutdown)
        scheduler = TaskScheduler(storage, reply, executor)
        scheduler.scheduler = sched.scheduler(clock, lambda _delay: None)
        scheduler.load_tasks()

        self.assertEqual(scheduler.next_id, 73)
        self.assertEqual(
            tuple((task.task_id, task.status, task.next_run) for task in scheduler.list_tasks()),
            (
                (3, "ACTIVE", 1_700_000_010.25),
                (8, "ACTIVE", 1_700_000_020.0),
                (15, "ACTIVE", 1_700_000_045.0),
                (24, "ACTIVE", 1_700_000_060.0),
                (41, "PAUSED", 1_700_000_005.0),
            ),
        )
        active_tasks = [scheduler.tasks[task_id] for task_id in (3, 8, 15, 24)]
        queue = scheduler.scheduler.queue
        self.assertEqual(queue, [task.event for task in active_tasks])
        self.assertEqual([event.time for event in queue], [task.next_run for task in active_tasks])
        self.assertEqual(scheduler.tasks[41].args, ("104", [("text", "暂停样本")]))
        self.assertEqual(reply.mock_calls, [])

        other = TaskScheduler(other_storage, other_reply, executor)
        other.scheduler = sched.scheduler(clock, lambda _delay: None)
        other.load_tasks()
        self.assertEqual(other.list_tasks(), ())
        self.assertEqual(other.add_interval_task(
            "to_user", ("301", [("text", "独立发送端")]), interval_seconds=30, count=2,
        ), 1)
        pending = other.add_interval_task("to_group", ("401", [("text", "已删除")]), count=1)
        self.assertTrue(other.remove_task(pending))
        self.assertEqual(storage.load_scheduler_state(), LEGACY_SCHEDULER_SNAPSHOT)

        clock.return_value = 1_700_000_060.0
        scheduler.scheduler.run(blocking=False)
        other.scheduler.run(blocking=False)

        self.assertEqual([task["task_id"] for task in storage.load_scheduler_state()[1:]], [3, 8, 15, 24, 41])
        other_next_id, other_task = other_storage.load_scheduler_state()
        self.assertEqual(other_next_id, 3)
        self.assertEqual((other_task["task_id"], other_task["function_name"], other_task["executions"]), (1, "to_user", 1))
        self.assertEqual((other_task["status"], other_task["next_run"]), (task_models.TaskStatus.ACTIVE.value, 1_700_000_090.0))
        self.assertEqual(other_reply.mock_calls, [call.send_private_msg(user_id="301", messages=[("text", "独立发送端")])])

        self.assertEqual(
            reply.mock_calls,
            [
                call.send_private_msg(user_id="101", messages=[("text", "单人样本")]),
                call.send_group_msg(group_id="201", messages=[("text", "单群样本"), ("face", "14")]),
                call.send_private_msg(user_id="102", messages=[("text", "多人样本")]),
                call.send_private_msg(user_id="103", messages=[("text", "多人样本")]),
                call.send_group_msg(group_id="202", messages=[("text", "多群样本")]),
                call.send_group_msg(group_id="203", messages=[("text", "多群样本")]),
            ],
        )
