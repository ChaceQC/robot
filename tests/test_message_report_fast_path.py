from __future__ import annotations

import logging
import unittest
from unittest.mock import Mock, patch

from robot_core.events import services
from robot_core.events.services import MessageEventReporter


class MessageReportFastPathTests(unittest.TestCase):
    def test_message_report_writes_directly_to_log_bus_and_file_queue(self) -> None:
        msg = Mock()
        msg.formated_all.return_value = "formatted message"
        reporter = MessageEventReporter()

        with (
            patch.object(services.time, "time", return_value=123.5),
            patch.object(services.logger.log_bus, "publish") as publish,
            patch.object(services.logger, "enqueue_file_log") as enqueue_file_log,
            patch.object(services.message_log, "info") as legacy_info,
        ):
            reporter.report_message(msg)

        msg.formated_all.assert_called_once_with()
        legacy_info.assert_not_called()
        publish.assert_called_once()
        event = publish.call_args.args[0]
        self.assertEqual(event.channel, "message")
        self.assertEqual(event.level, "INFO")
        self.assertEqual(event.message, "formatted message")
        self.assertEqual(event.created, 123.5)
        self.assertEqual(event.logger_name, "robot.message")
        enqueue_file_log.assert_called_once_with(
            "robot.message",
            logging.INFO,
            "%s",
            ("formatted message",),
            pathname=services.__file__,
        )


if __name__ == "__main__":
    unittest.main()
