from __future__ import annotations

import threading
import unittest
from types import SimpleNamespace

from robot_core.commands.services import MessageStatsRecorder
from robot_core.persistence.storage import SQLiteStorage


class FakeStatsStorage:
    def __init__(self) -> None:
        self.batches: list[list[tuple[str, str, str, str, int]]] = []
        self.flushed = threading.Event()

    def increment_message_stats(self, rows) -> None:
        self.batches.append(list(rows))
        self.flushed.set()


def group_message(*, nickname: str = "测试用户"):
    return SimpleNamespace(
        is_message=True,
        is_group=True,
        group_id="10001",
        user_id="20002",
        time=1_700_000_000,
        sender_name=nickname,
    )


class MessageStatsRecorderTests(unittest.TestCase):
    def test_worker_starts_once_when_activated(self) -> None:
        recorder = MessageStatsRecorder(FakeStatsStorage(), flush_interval=60)
        try:
            self.assertIsNone(recorder._thread)
            recorder.start()
            thread = recorder._thread
            recorder.start()
            self.assertIs(recorder._thread, thread)
            self.assertTrue(recorder._thread.is_alive())
        finally:
            recorder.close()

    def test_record_aggregates_without_synchronous_storage_write(self) -> None:
        storage = FakeStatsStorage()
        recorder = MessageStatsRecorder(storage, flush_interval=60)

        recorder.record(group_message(nickname="旧昵称"))
        recorder.record(group_message(nickname="新昵称"))

        self.assertEqual(storage.batches, [])
        recorder.flush()
        recorder.close()

        self.assertEqual(len(storage.batches), 1)
        self.assertEqual(storage.batches[0][0][0], "10001")
        self.assertEqual(storage.batches[0][0][2], "20002")
        self.assertEqual(storage.batches[0][0][3], "新昵称")
        self.assertEqual(storage.batches[0][0][4], 2)

    def test_background_worker_flushes_pending_stats(self) -> None:
        storage = FakeStatsStorage()
        recorder = MessageStatsRecorder(storage, flush_interval=0.05)
        recorder.start()

        recorder.record(group_message())

        self.assertTrue(storage.flushed.wait(timeout=1))
        recorder.close()
        self.assertEqual(storage.batches[0][0][4], 1)

    def test_close_flushes_before_returning(self) -> None:
        storage = FakeStatsStorage()
        recorder = MessageStatsRecorder(storage, flush_interval=60)

        recorder.record(group_message())
        recorder.close()

        self.assertEqual(len(storage.batches), 1)
        self.assertEqual(storage.batches[0][0][4], 1)


class MessageStatsRepositoryTests(unittest.TestCase):
    def test_increment_many_adds_aggregated_counts(self) -> None:
        storage = SQLiteStorage(":memory:")
        try:
            storage.increment_message_stats(
                [
                    ("10001", "2026-07-12", "20002", "测试用户", 3),
                    ("10001", "2026-07-12", "30003", "另一用户", 2),
                ]
            )
            storage.increment_message_stats(
                [("10001", "2026-07-12", "20002", "新昵称", 4)]
            )

            stats = storage.get_message_stats("10001", "2026-07-12")
            self.assertEqual(stats["20002"], ["新昵称", 7])
            self.assertEqual(stats["30003"], ["另一用户", 2])
        finally:
            storage.close()


if __name__ == "__main__":
    unittest.main()
