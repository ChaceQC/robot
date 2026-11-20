from __future__ import annotations

import sched
import unittest
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from plugins.scheduler.services import task_models, task_persistence
from plugins.scheduler.services.task_models import TaskStatus
from plugins.scheduler.services.task_scheduler import TaskScheduler
from robot_core.persistence.storage import SQLiteStorage
from tests.fixtures.scheduler_legacy_snapshot import LEGACY_SCHEDULER_SNAPSHOT
from tests.test_plugin_regressions import definitions


class ArchitectureA00BaselineTests(unittest.TestCase):
    def test_legacy_scheduler_snapshot_restores_and_delivers(self):
        database_path = Path(self.enterContext(TemporaryDirectory())) / "scheduler.db"
        with closing(SQLiteStorage(database_path)) as writer:
            writer.save_scheduler_state(LEGACY_SCHEDULER_SNAPSHOT)

        storage = self.enterContext(closing(SQLiteStorage(database_path)))
        self.enterContext(patch.object(task_persistence, "get_storage", return_value=storage))
        clock = Mock(return_value=1_700_000_000.0)
        self.enterContext(patch.object(task_models, "time", SimpleNamespace(time=clock)))
        reply = Mock()
        delivery = definitions("plugins/scheduler/services/delivery.py", reply=reply)

        scheduler = TaskScheduler()
        scheduler.scheduler = sched.scheduler(clock, lambda _delay: None)
        for send in (delivery.to_user, delivery.to_group, delivery.to_users, delivery.to_groups):
            scheduler.register_function(send)
        scheduler.load_tasks()

        self.assertEqual(scheduler.next_id, 73)
        self.assertEqual(
            {task_id: (task.status, task.next_run) for task_id, task in scheduler.tasks.items()},
            {
                3: (TaskStatus.ACTIVE, 1_700_000_010.25),
                8: (TaskStatus.ACTIVE, 1_700_000_020.0),
                15: (TaskStatus.ACTIVE, 1_700_000_045.0),
                24: (TaskStatus.ACTIVE, 1_700_000_060.0),
                41: (TaskStatus.PAUSED, 1_700_000_005.0),
            },
        )
        active_tasks = [scheduler.tasks[task_id] for task_id in (3, 8, 15, 24)]
        queue = scheduler.scheduler.queue
        self.assertEqual(queue, [task.event for task in active_tasks])
        self.assertEqual([event.time for event in queue], [task.next_run for task in active_tasks])
        self.assertEqual(scheduler.tasks[41].args, ("104", [("text", "暂停样本")]))
        self.assertEqual(reply.mock_calls, [])

        clock.return_value = 1_700_000_060.0
        scheduler.scheduler.run(blocking=False)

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
