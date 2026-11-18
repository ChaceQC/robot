from __future__ import annotations

import logging
import unittest
from unittest.mock import patch

from robot_core.commands import pipeline as command_pipeline
from robot_core.commands.pipeline import CommandPipeline


class MessageStatsStep:
    def handle(self, context) -> None:
        return None


class CommandMatchStep:
    def handle(self, context) -> None:
        return None


class CommandHandlerExecutionStep:
    def handle(self, context) -> None:
        return None


class CommandTimingFastPathTests(unittest.TestCase):
    def test_timing_log_writes_directly_to_log_bus_and_file_queue(self) -> None:
        pipeline = CommandPipeline(
            [
                MessageStatsStep(),
                CommandMatchStep(),
                CommandHandlerExecutionStep(),
            ]
        )

        with (
            patch.object(
                command_pipeline.time,
                "perf_counter",
                side_effect=[0.0, 0.0, 0.001, 0.001, 0.003, 0.003, 0.006, 0.006],
            ),
            patch.object(command_pipeline.time, "time", return_value=123.5),
            patch.object(command_pipeline.logger.log_bus, "publish") as publish,
            patch.object(command_pipeline.logger, "enqueue_file_log") as enqueue_file_log,
        ):
            pipeline.execute(object())  # type: ignore[arg-type]

        publish.assert_called_once()
        event = publish.call_args.args[0]
        expected = (
            "命令处理分段 stats=1.000ms match=2.000ms "
            "handlers=3.000ms total=6.000ms"
        )
        self.assertEqual(event.channel, "system")
        self.assertEqual(event.level, "DEBUG")
        self.assertEqual(event.message, expected)
        self.assertEqual(event.created, 123.5)
        self.assertEqual(event.logger_name, "robot.bot")
        enqueue_file_log.assert_called_once_with(
            "robot.bot",
            logging.DEBUG,
            "%s",
            (expected,),
            pathname=command_pipeline.__file__,
        )

    def test_timing_log_is_skipped_at_or_below_point_two_milliseconds(self) -> None:
        pipeline = CommandPipeline(
            [
                MessageStatsStep(),
                CommandMatchStep(),
                CommandHandlerExecutionStep(),
            ]
        )

        with (
            patch.object(
                command_pipeline.time,
                "perf_counter",
                side_effect=[
                    0.0,
                    0.0,
                    0.00005,
                    0.00005,
                    0.00010,
                    0.00010,
                    0.00015,
                    0.00020,
                ],
            ),
            patch.object(command_pipeline.logger.log_bus, "publish") as publish,
            patch.object(command_pipeline.logger, "enqueue_file_log") as enqueue_file_log,
        ):
            pipeline.execute(object())  # type: ignore[arg-type]

        publish.assert_not_called()
        enqueue_file_log.assert_not_called()


if __name__ == "__main__":
    unittest.main()
