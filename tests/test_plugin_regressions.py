from __future__ import annotations

import ast
import copy
from pathlib import Path
import random
import re
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch


ROOT = Path(__file__).resolve().parents[1]


def definitions(path: str, **bindings):
    """Load production definitions without plugin startup, credentials or DB I/O."""
    source = ast.parse((ROOT / path).read_text(encoding="utf-8"))
    body = [ast.ImportFrom(module="__future__", names=[ast.alias(name="annotations")], level=0)]
    body.extend(node for node in source.body if isinstance(node, (ast.FunctionDef, ast.ClassDef)))
    namespace = {"__name__": "isolated_plugin", **bindings}
    exec(compile(ast.fix_missing_locations(ast.Module(body=body, type_ignores=[])), str(ROOT / path), "exec"), namespace)
    return SimpleNamespace(**namespace)


class PluginRegressionTests(unittest.TestCase):
    def test_delete_running_task_prevents_rescheduling(self):
        from plugins.scheduler.services.task_scheduler import TaskScheduler
        from robot_core.application.background import BackgroundExecutor

        executor = BackgroundExecutor(max_workers=1)
        self.addCleanup(executor.shutdown)
        service = TaskScheduler(Mock(), Mock(), executor)
        started = threading.Event()
        finish = threading.Event()

        def delivery():
            started.set()
            if not finish.wait(2):
                raise RuntimeError("test delivery was not released")

        task_id = service.add_interval_task(delivery, interval_seconds=60)
        service.scheduler.timefunc = Mock(return_value=service.tasks[task_id].next_run)
        worker = threading.Thread(target=lambda: service.scheduler.run(blocking=False), daemon=True)
        worker.start()
        try:
            self.assertTrue(started.wait(2))
            self.assertTrue(service.remove_task(task_id))
        finally:
            finish.set()
            worker.join(2)
        self.assertFalse(worker.is_alive())
        self.assertNotIn(task_id, service.tasks)
        self.assertEqual(service.scheduler.queue, [])

    def test_due_tasks_retry_in_order_when_executor_is_full(self):
        from plugins.scheduler.services import task_models
        from plugins.scheduler.services.task_scheduler import TaskScheduler
        from robot_core.application.background import BackgroundExecutor

        executor = BackgroundExecutor(max_workers=1)
        self.addCleanup(executor.shutdown)
        release = threading.Event()
        self.addCleanup(release.set)
        self.assertIsNotNone(executor.submit(release.wait, 5))
        rejected = threading.Event()
        submit = executor.submit

        def track_submission(work):
            future = submit(work)
            if future is None:
                rejected.set()
            return future

        self.enterContext(patch.object(executor, "submit", side_effect=track_submission))
        clock = Mock(return_value=1000)
        self.enterContext(patch.object(task_models, "time", SimpleNamespace(time=clock)))
        reply = Mock()
        service = TaskScheduler(Mock(), reply, executor)
        service.scheduler.timefunc = clock
        for recipient in ("101", "102"):
            service.add_interval_task("to_user", (recipient, [("text", "提醒")]), count=1)

        clock.return_value = 1001
        worker = threading.Thread(target=lambda: service.scheduler.run(blocking=False), daemon=True)
        worker.start()
        try:
            self.assertTrue(rejected.wait(2))
            self.assertEqual([(row.executions, row.next_run) for row in service.list_tasks()], [(0, 1001), (0, 1001)])
            reply.send_private_msg.assert_not_called()
        finally:
            release.set()
            worker.join(3)

        self.assertFalse(worker.is_alive())
        self.assertEqual([item.kwargs["user_id"] for item in reply.send_private_msg.call_args_list], ["101", "102"])
        self.assertEqual([(row.status, row.executions) for row in service.list_tasks()], [("COMPLETED", 1)] * 2)

    def test_restore_interval_preserves_due_time_and_handles_old_snapshots(self):
        from plugins.scheduler.services import task_models as models

        def delivery():
            pass

        with patch.object(time, "time", return_value=1000):
            task = models.ScheduledTask(1, models.TaskType.INTERVAL, delivery, interval_seconds=3600)
            task.executions = 4
            task.next_run = 2500
            snapshot = task.to_dict()
            restored = models.ScheduledTask.from_dict(snapshot, {"delivery": delivery})
            self.assertEqual(restored.next_run, 2500)
            self.assertEqual(restored.executions, 4)
            for due in (None, 900):
                old = dict(snapshot)
                if due is None:
                    old.pop("next_run")
                else:
                    old["next_run"] = due
                restored = models.ScheduledTask.from_dict(old, {"delivery": delivery})
                self.assertEqual(restored.next_run, 4600)

    def test_scheduler_preserves_entire_message_for_every_target_and_schedule(self):
        from datetime import time as clock_time

        from plugins.scheduler.features.controller import SchedulerController

        targets = (
            (1, "to_user", "123", "123"),
            (2, "to_group", "123", "123"),
            (3, "to_users", "123,456", ["123", "456"]),
            (4, "to_groups", "123,456", ["123", "456"]),
        )
        schedules = (
            ("1 60", "add_interval_task", {"interval_seconds": 60}),
            ("2 12:00:00", "add_daily_task", {"daily_time": clock_time(12)}),
            ("3 1 12:00:00", "add_weekly_task", {"weekly_day": 1, "weekly_time": clock_time(12)}),
        )
        body = " 晚上八点  开会讨论 hello world "
        for target, function, recipients, expected_recipients in targets:
            for schedule, method, timing in schedules:
                with self.subTest(target=target, schedule=method):
                    scheduler, reply = Mock(), Mock()
                    controller = SchedulerController(scheduler, reply)
                    text = f"#定时消息 添加 {target} {schedule} 2 {recipients} {body}"
                    msg = SimpleNamespace(
                        messages=[
                            {"type": "text", "data": {"text": text}},
                            {"type": "face", "data": {"id": "14"}},
                            {"type": "text", "data": {"text": "  别迟到"}},
                        ],
                        is_group=True, group_id="group", user_id="user",
                    )
                    controller.to_open(msg)
                    getattr(scheduler, method).assert_called_once_with(
                        function=function, count=2, **timing,
                        args=(expected_recipients, [("text", body), ("face", "14"), ("text", "  别迟到")]),
                    )
                    self.assertEqual(msg.messages[0]["data"]["text"], text)
                    reply.send_group_msg.assert_called_once_with(
                        group_id="group", messages=[("at", "user"), ("text", "\n"), ("text", "操作成功！")],
                    )

    def test_ai_failed_answer_and_failed_error_notice_release_user(self):
        from plugins.ai_talk.services import executor
        from plugins.ai_talk.settings.runtime import TalkSettings

        state = SimpleNamespace(
            is_current=Mock(return_value=True), update_run=Mock(), finish=Mock(),
            history_digest=Mock(return_value="base"),
            close_checkpoint=lambda checkpoint, *args: checkpoint,
        )
        storage = Mock()
        sender = SimpleNamespace(send_text=Mock(side_effect=RuntimeError("notice failed")))
        worker = executor.SingleTurnExecutor(storage, Mock(), sender)
        lease = SimpleNamespace(
            run_id="run", user_id="user", messages=[], base_message_count=0, received=1,
            check_cancelled=Mock(), cancel_event=threading.Event(), progress_stop=threading.Event(),
            committed=False,
        )
        with patch.object(executor, "state", state), patch.object(
            executor.chat_client, "provider_profile", side_effect=RuntimeError("offline"),
        ):
            worker.run(
                SimpleNamespace(trigger=SimpleNamespace(provider="ds"), images=[]),
                SimpleNamespace(user_id="user", self_id="bot", is_group=False),
                lease, TalkSettings(),
            )
        state.finish.assert_called_once_with(lease)
        sender.send_text.assert_called_once()

    def test_music_search_preserves_other_users(self):
        searches = {}
        module = definitions(
            "plugins/music/features/music_search.py", search_list=searches,
            requests=Mock(), reply=Mock(), Type=SimpleNamespace(Msg=SimpleNamespace(text="text", reply="reply")),
        )
        for user, song in (("a", "first"), ("b", "second"), ("a", "third")):
            module.handle(SimpleNamespace(
                is_group=True, message_len=1, group_id="group", user_id=user, message_id="message",
                messages=[{"type": "text", "data": {"text": f"#点歌{song}"}}],
            ))
        self.assertEqual(searches, {"group": {"a": "third", "b": "second"}})

    def test_failed_card_task_releases_slot_even_if_notification_fails(self):
        tasks = {"group": {"user": "name"}}
        reply = Mock()
        reply.get_group_member_info.side_effect = RuntimeError("offline")
        reply.send_group_msg.side_effect = RuntimeError("notice failed")
        module = definitions(
            "plugins/core_group_admin/cards/locked_card.py", task_list=tasks,
            MAX_TASK=49, GAP_TIME=300, task_lock=threading.Lock(), threading=threading,
            reply=reply, Type=SimpleNamespace(Msg=SimpleNamespace(at="at", text="text")),
        )
        with self.assertRaisesRegex(RuntimeError, "notice failed"):
            module.to_locked_card("group", "user")
        self.assertEqual(tasks, {})
        self.assertEqual(module.to_locked_card.__globals__["MAX_TASK"], 50)
        module._release_task("group", "user")
        self.assertEqual(module.to_locked_card.__globals__["MAX_TASK"], 50)
        reply.send_group_msg.side_effect = None
        start = Mock()
        module.handle.__globals__["add_task"] = start
        module.handle(SimpleNamespace(
            is_group=True, group_id="group", user_id="user",
            messages=[{"data": {"text": "#固定群昵称 new name"}}],
        ))
        start.assert_called_once_with(module.to_locked_card, "group", "user")
        self.assertEqual(tasks, {"group": {"user": "new name"}})
        self.assertEqual(module.to_locked_card.__globals__["MAX_TASK"], 49)

    def test_fortune_does_not_change_global_random_state(self):
        reply = Mock()
        import hashlib
        import datetime as datetime_module
        module = definitions(
            "plugins/fortune/features/fortune.py", hashlib=hashlib, datetime=datetime_module,
            random=random, reply=reply, logger=Mock(), Type=SimpleNamespace(Msg=SimpleNamespace(text="text")),
        )
        msg = SimpleNamespace(user_id="user", is_group=True, group_id="group")
        before = random.getstate()
        module.fortune_handler(msg)
        first = reply.send_group_msg.call_args
        module.fortune_handler(msg)
        self.assertEqual(first, reply.send_group_msg.call_args)
        self.assertEqual(before, random.getstate())

    def test_github_dot_repository_is_not_truncated(self):
        module = definitions("plugins/github_opengraph/features/github_opengraph.py")
        self.assertEqual(
            module.get_github_url("https://github.com/microsoft/vscode.d.ts/tree/main https://github.com/user/a-b_c"),
            ["https://github.com/microsoft/vscode.d.ts", "https://github.com/user/a-b_c"],
        )

    def test_nowcoder_reports_false_send_result_for_group_and_private(self):
        reply = Mock()
        reply.send_forward_msg.return_value = False
        module = definitions(
            "plugins/nowcoder/features/random_problem.py", reply=reply,
            Type=SimpleNamespace(Msg=SimpleNamespace(node="node", text="text", image="image")),
        )
        detail = SimpleNamespace(problem_id="1", title="title", url="https://example.com")
        for is_group in (True, False):
            with self.subTest(is_group=is_group):
                msg = SimpleNamespace(is_group=is_group, group_id="group", user_id="user", self_id="bot")
                with self.assertRaisesRegex(RuntimeError, "合并转发发送失败"):
                    module._send_problem_forward(msg, detail, Path("unused.png"))


if __name__ == "__main__":
    unittest.main()
