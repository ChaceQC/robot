from __future__ import annotations

import logging
import queue
import unittest
from unittest.mock import patch

from robot_core.observability.logger.handlers import LocalQueueHandler
from robot_core.observability.logger import setup as logger_setup


class TrackedString:
    def __init__(self) -> None:
        self.calls = 0

    def __str__(self) -> str:
        self.calls += 1
        return "value"


class LocalQueueHandlerTests(unittest.TestCase):
    def test_prepare_does_not_format_record_in_caller_thread(self) -> None:
        value = TrackedString()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname=__file__,
            lineno=1,
            msg="item=%s",
            args=(value,),
            exc_info=None,
        )
        handler = LocalQueueHandler(queue.SimpleQueue())

        prepared = handler.prepare(record)

        self.assertEqual(value.calls, 0)
        self.assertEqual(prepared.getMessage(), "item=value")
        self.assertEqual(value.calls, 1)

    def test_direct_file_enqueue_preserves_lazy_formatting(self) -> None:
        file_queue: queue.SimpleQueue[logging.LogRecord] = queue.SimpleQueue()
        value = TrackedString()

        with patch.object(logger_setup, "_file_queue", file_queue):
            logger_setup.enqueue_file_log(
                "robot.message",
                logging.DEBUG,
                "item=%s",
                (value,),
            )

        self.assertEqual(value.calls, 0)
        record = file_queue.get_nowait()
        self.assertEqual(record.getMessage(), "item=value")
        self.assertEqual(value.calls, 1)


if __name__ == "__main__":
    unittest.main()
