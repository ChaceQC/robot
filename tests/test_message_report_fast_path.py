from __future__ import annotations

import json
import logging
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from robot_core.commands.models import CmdType
from robot_core.commands.router import CommandRouter
from robot_core.events import services
from robot_core.events.display_names import MessageDisplayNameResolver
from robot_core.events.pipeline import MessageEventPipeline
from robot_core.events.replies import MessageReplyResolver
from robot_core.events.services import MessageEventReporter
from robot_napcat.api.client import Api
from robot_napcat.message.parser import RawEventParser
from robot_napcat.reply import Reply


class MessageReportFastPathTests(unittest.TestCase):
    def test_group_reply_routes_and_logs_without_napcat_requests(self) -> None:
        reply = Reply(SimpleNamespace(self_id="1"))
        self.addCleanup(reply.session.close)
        reply.cache.set((Api.get_group_member_info, "3", "4"), {"member_name": "缓存成员"})
        router = CommandRouter(SimpleNamespace(can_execute=lambda msg: True, has_permission=lambda *_: True))
        router.add(CmdType.text, lambda msg: None, "hello", plugin="greeting")
        matched = []
        pipeline = MessageEventPipeline(
            parser=RawEventParser(),
            display_names=MessageDisplayNameResolver(reply.cache),
            reply_resolver=MessageReplyResolver(reply),
            command_executor=SimpleNamespace(execute=lambda msg: matched.extend(router.match(msg))),
        )
        segments = [
            {"type": "reply", "data": {"id": "42"}},
            {"type": "at", "data": {"qq": "4"}},
            {"type": "at", "data": {"qq": "5"}},
            {"type": "text", "data": {"text": "hello"}},
        ]
        raw_event = json.dumps({
            "self_id": 1, "post_type": "message", "message_type": "group",
            "group_id": 3, "user_id": 2, "message_id": 7, "message": segments,
        })

        with (
            patch.object(reply, "request", side_effect=AssertionError("unexpected NapCat request")) as request,
            patch.object(services.logger.log_bus, "publish") as publish,
            patch.object(services.logger, "enqueue_file_log"),
        ):
            self.assertEqual(pipeline.process(raw_event), "accepted")
            self.assertEqual(reply.get_msg("7")["message"], segments)

        request.assert_not_called()
        self.assertEqual([entry.plugin for entry in matched], ["greeting"])
        self.assertIn(
            "【接收消息】 群 [3] [2]：[回复 42] [@缓存成员（4）] [@5] hello",
            [call.args[0].message for call in publish.call_args_list],
        )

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
