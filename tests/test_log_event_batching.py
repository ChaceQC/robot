from __future__ import annotations

import threading
import unittest

from robot_core.observability.logger.events import LogBus, LogEvent


def event(message: str) -> LogEvent:
    return LogEvent(
        channel="message",
        level="INFO",
        message=message,
        created=0,
        logger_name="test",
    )


class LogEventBatchingTests(unittest.TestCase):
    def test_batch_is_invisible_until_context_exits(self) -> None:
        bus = LogBus()

        with bus.batch():
            bus.publish(event("a"))
            bus.publish(event("b"))
            self.assertEqual(bus.tail(), [])

        self.assertEqual([item.message for item in bus.tail()], ["a", "b"])

    def test_concurrent_batches_remain_contiguous(self) -> None:
        bus = LogBus()
        first_ready = threading.Event()
        second_finished = threading.Event()

        def first_worker() -> None:
            with bus.batch():
                bus.publish(event("a1"))
                first_ready.set()
                second_finished.wait(timeout=1)
                bus.publish(event("a2"))

        def second_worker() -> None:
            first_ready.wait(timeout=1)
            with bus.batch():
                bus.publish(event("b1"))
                bus.publish(event("b2"))
            second_finished.set()

        first = threading.Thread(target=first_worker)
        second = threading.Thread(target=second_worker)
        first.start()
        second.start()
        first.join(timeout=2)
        second.join(timeout=2)

        self.assertEqual(
            [item.message for item in bus.tail()],
            ["b1", "b2", "a1", "a2"],
        )

    def test_nested_batches_are_flushed_by_outer_context(self) -> None:
        bus = LogBus()

        with bus.batch():
            bus.publish(event("outer"))
            with bus.batch():
                bus.publish(event("inner"))
            self.assertEqual(bus.tail(), [])

        self.assertEqual([item.message for item in bus.tail()], ["outer", "inner"])


if __name__ == "__main__":
    unittest.main()
