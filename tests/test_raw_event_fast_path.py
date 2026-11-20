from __future__ import annotations

import json
import unittest
from types import SimpleNamespace

from robot_core.commands.models import CmdType
from robot_core.commands.router import CommandRouter
from robot_core.observability.logger.events import LogEvent
from robot_core.persistence.storage import SQLiteStorage
from robot_core.security.permissions import Permission, PermissionService
from robot_napcat.message import Message
from robot_napcat.message.parser import RawEventParser
from robot_terminal.presenters.logs.rows import LogRowPresenter


class RawEventFastPathTests(unittest.TestCase):
    def test_msgspec_parser_builds_message(self) -> None:
        parser = RawEventParser()

        msg = parser.parse(
            '{"self_id":3029656277,"user_id":123,"post_type":"message",'
            '"message_type":"group","group_id":456,'
            '"message":[{"type":"text","data":{"text":"hello"}}]}'
        )

        self.assertEqual(msg.self_id, "3029656277")
        self.assertEqual(msg.user_id, "123")
        self.assertEqual(msg.group_id, "456")
        self.assertEqual(msg.raw_message, "hello")

    def test_adapter_preserves_command_scope_and_access(self) -> None:
        storage = SQLiteStorage(":memory:")
        self.addCleanup(storage.close)
        storage.add_permission("white_group", "3")
        storage.add_permission("white_user", "4")
        permissions = PermissionService(
            storage, SimpleNamespace(owner_id="9", using_black=False, using_white=True)
        )
        router = CommandRouter(permissions)
        router.add(CmdType.text, lambda msg: None, "hello", Permission.users, plugin="text")
        router.add(
            CmdType.message,
            lambda msg: None,
            lambda msg: msg.messages[0]["type"] == "reply",
            Permission.users,
            plugin="reply",
        )
        router.add(CmdType.notice_group_increase, lambda msg: None, plugin="join")
        parser = RawEventParser()
        text = {"type": "text", "data": {"text": "hello"}}
        group = {
            "post_type": "message", "message_type": "group", "group_id": 3,
            "user_id": 2, "message_id": 7, "message": [text],
        }
        private = {
            "post_type": "message", "message_type": "private", "user_id": 4,
            "message_id": 8, "message": [{"type": "reply", "data": {"id": "7"}}, text],
        }
        notice = {"post_type": "notice", "notice_type": "group_increase", "group_id": 3, "user_id": 2}

        for payload, scope, access_reason, commands in (
            (group, ("3", "2", "7"), "", ["text"]),
            (private, (None, "4", "8"), "", ["text", "reply"]),
            (private | {"user_id": 5}, (None, "5", "8"), "white_user", []),
            (notice, ("3", "2", None), "", ["join"]),
        ):
            with self.subTest(payload=payload):
                for msg in (parser.parse(json.dumps(payload)), Message(payload, log_raw=False)):
                    self.assertEqual((msg.group_id, msg.user_id, msg.message_id), scope)
                    self.assertEqual(permissions.access_policy.decide(msg).reason, access_reason)
                    self.assertEqual([entry.plugin for entry in router.match(msg)], commands)

    def test_msgspec_parser_rejects_non_object_top_level(self) -> None:
        parser = RawEventParser()

        with self.assertRaises(ValueError):
            parser.parse("[1,2,3]")

    def test_full_raw_event_is_materialized_only_when_accessed(self) -> None:
        parser = RawEventParser()
        msg = parser.parse(
            '{"self_id":1,"user_id":2,"post_type":"message",'
            '"message_type":"private","message":[{"type":"text","data":{"text":"hello"}}],'
            '"unknown_payload":{"value":3},"raw":{"records":[{"id":4}]}}'
        )

        self.assertIsNone(msg._raw_event)
        self.assertNotIn("raw", msg.event_data)
        self.assertIsNone(msg._raw_event)
        self.assertEqual(msg.raw_event["unknown_payload"], {"value": 3})
        self.assertEqual(msg.raw_event["raw"]["records"], [{"id": 4}])

    def test_typed_raw_elements_supply_at_display_name(self) -> None:
        parser = RawEventParser()
        msg = parser.parse(
            '{"self_id":1,"user_id":2,"post_type":"message",'
            '"message_type":"group","group_id":3,'
            '"message":[{"type":"at","data":{"qq":"123"}}],'
            '"raw":{"elements":[{"textElement":{"atUid":"123","content":"@Alice"},'
            '"faceElement":null,"picElement":null}],"records":[{"large":"ignored"}]}}'
        )

        self.assertEqual(msg.display_person("123"), "Alice（123）")
        self.assertEqual(msg.event_data["message"][0]["data"]["name"], "Alice")
        self.assertEqual(Message(msg.event_data, log_raw=False).display_person("123"), "Alice（123）")
        self.assertIsNone(msg._raw_event)

    def test_group_upload_uses_typed_top_level_file_info(self) -> None:
        parser = RawEventParser()
        msg = parser.parse(
            '{"self_id":1,"user_id":2,"post_type":"notice",'
            '"notice_type":"group_upload","group_id":3,'
            '"file":{"id":"file-id","name":"report.txt"}}'
        )

        self.assertIn("report.txt", msg.formated_all())

    def test_raw_event_prefix_is_added_only_by_presenter(self) -> None:
        event = LogEvent(
            channel="message",
            level="DEBUG",
            message='{"post_type":"message"}',
            created=0,
            logger_name="robot.message",
            raw_event=True,
        )

        row = LogRowPresenter.event_to_row(event)

        self.assertTrue(row["raw_event"])
        self.assertEqual(row["message"], 'raw event: {"post_type":"message"}')


if __name__ == "__main__":
    unittest.main()
