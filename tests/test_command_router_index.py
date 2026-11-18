from __future__ import annotations

import unittest

from robot_core.commands.models import CmdType
from robot_core.commands.router import CommandRouter


class AllowAllPermissions:
    def can_execute(self, msg) -> bool:
        return True

    def has_permission(self, permission: str, user_id: str | None) -> bool:
        return True


class FakeMessage:
    def __init__(
        self,
        text: str = "",
        *,
        at_self: bool = False,
        is_message: bool = True,
        notice_type: str | None = None,
    ) -> None:
        self.is_message = is_message
        self.raw_message = text
        self.self_id = "999"
        self.user_id = "123"
        self.notice_type = notice_type
        self.sub_type = None
        self.request_type = None
        self.messages = []
        if text:
            self.messages.append({"type": "text", "data": {"text": text}})
        if at_self:
            self.messages.append({"type": "at", "data": {"qq": self.self_id}})

    def formated(self) -> str:
        return self.raw_message


def empty_handler(msg) -> None:
    return None


class CommandRouterIndexTests(unittest.TestCase):
    def setUp(self) -> None:
        self.router = CommandRouter(AllowAllPermissions())

    def test_text_prefix_index_returns_only_matching_prefixes(self) -> None:
        self.router.add(CmdType.text, empty_handler, "", plugin="repeater", feature="all_text")
        self.router.add(CmdType.text, empty_handler, "#ds", plugin="ai", feature="ds")
        self.router.add(CmdType.text, empty_handler, "#天气", plugin="weather", feature="weather")

        candidates = self.router.index.candidates(FakeMessage("#ds 晚上好"))

        self.assertEqual(
            [(entry.plugin, entry.feature) for entry in candidates],
            [("repeater", "all_text"), ("ai", "ds")],
        )

    def test_message_candidates_include_regex_and_at_types(self) -> None:
        self.router.add(CmdType.re, empty_handler, lambda text: text.endswith("ok"), plugin="regex")
        self.router.add(CmdType.at, empty_handler, None, plugin="at")

        matched = self.router.match(FakeMessage("ok", at_self=True))

        self.assertEqual([entry.plugin for entry in matched], ["regex", "at"])

    def test_event_index_uses_exact_event_type(self) -> None:
        self.router.add("group_increase", empty_handler, None, plugin="join")
        self.router.add("group_decrease", empty_handler, None, plugin="leave")

        matched = self.router.match(
            FakeMessage(is_message=False, notice_type="group_increase")
        )

        self.assertEqual([entry.plugin for entry in matched], ["join"])

    def test_message_predicate_receives_complete_event_once(self) -> None:
        seen = []

        def predicate(msg):
            seen.append(msg)
            return any(part["type"] == "reply" for part in msg.messages)

        self.router.add(CmdType.message, empty_handler, predicate, plugin="ai")
        msg = FakeMessage("#ds 解释", at_self=True)
        msg.messages.insert(0, {"type": "reply", "data": {"id": "previous"}})

        self.assertEqual([entry.plugin for entry in self.router.match(msg)], ["ai"])
        self.assertEqual(seen, [msg])
        self.assertEqual(self.router.index.candidates(FakeMessage(is_message=False)), [])

    def test_message_predicate_obeys_existing_permissions(self) -> None:
        self.router.add(CmdType.message, empty_handler, lambda msg: True, permission="owner", plugin="ai")
        self.router.permission_service.has_permission = lambda permission, user: False
        self.assertEqual(self.router.match(FakeMessage("hello", at_self=True)), [])
        self.router.permission_service.has_permission = lambda permission, user: True
        self.router.permission_service.can_execute = lambda msg: False
        self.assertEqual(self.router.match(FakeMessage("hello", at_self=True)), [])

    def test_removing_plugin_rebuilds_indexes(self) -> None:
        self.router.add(CmdType.text, empty_handler, "#ds", plugin="ai")
        self.router.add(CmdType.text, empty_handler, "#天气", plugin="weather")

        self.assertEqual(self.router.remove_plugin_commands("ai"), 1)

        self.assertEqual(
            self.router.index.candidates(FakeMessage("#ds 晚上好")),
            [],
        )


if __name__ == "__main__":
    unittest.main()
