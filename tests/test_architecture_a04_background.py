from __future__ import annotations

import unittest
from threading import Event

from robot_core.application.background import BackgroundExecutor


class BackgroundExecutorTests(unittest.TestCase):
    def test_rejects_when_busy_and_drains_after_stopping(self) -> None:
        executor = BackgroundExecutor(max_workers=1)
        self.addCleanup(executor.shutdown)
        entered, cancelled = Event(), Event()

        def task() -> bool:
            entered.set()
            return cancelled.wait(3)

        future = executor.submit(task, cancel_event=cancelled)
        self.assertIsNotNone(future)
        self.assertTrue(entered.wait(2))
        self.assertEqual(executor.active_count, 1)
        self.assertIsNone(executor.submit(lambda: None))

        executor.stop_accepting()
        self.assertTrue(executor.request_cancel(future))
        executor.shutdown()

        self.assertTrue(future.result())
        self.assertEqual(executor.active_count, 0)
        self.assertIsNone(executor.submit(lambda: None))
