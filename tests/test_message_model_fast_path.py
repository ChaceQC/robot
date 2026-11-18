from __future__ import annotations

import unittest
from unittest.mock import patch

from robot_napcat.message import Message
from robot_napcat.message.display_names import MessageDisplayNameRegistry
from robot_napcat.message.normalizer import MessageValueNormalizer
from robot_napcat.message_parts.log_formatter import DEFAULT_MESSAGE_LOG_FORMATTER


class MessageModelFastPathTests(unittest.TestCase):
    def test_valid_message_list_is_reused_without_copy(self) -> None:
        messages = [{"type": "text", "data": {"text": "hello"}}]

        normalized = MessageValueNormalizer.normalize_messages(messages)

        self.assertIs(normalized, messages)

    def test_raw_elements_are_not_scanned_without_at_segment(self) -> None:
        registry = MessageDisplayNameRegistry(
            raw_event={"raw": {"elements": [{"textElement": {"atUid": "123"}}]}},
            messages=[{"type": "text", "data": {"text": "hello"}}],
        )

        with patch.object(registry, "remember_at_display_names_from_raw") as scan:
            registry.initialize(user_id="123", sender_name="user")

        scan.assert_not_called()

    def test_raw_elements_are_scanned_when_at_segment_exists(self) -> None:
        registry = MessageDisplayNameRegistry(
            raw_event={"raw": {"elements": [{"textElement": {"atUid": "123"}}]}},
            messages=[{"type": "at", "data": {"qq": "123"}}],
        )

        with patch.object(registry, "remember_at_display_names_from_raw") as scan:
            registry.initialize(user_id="123", sender_name="user")

        scan.assert_called_once()

    def test_message_reuses_default_log_formatter(self) -> None:
        msg = Message(
            {
                "self_id": 1,
                "user_id": 2,
                "post_type": "message",
                "message_type": "private",
                "message": [{"type": "text", "data": {"text": "hello"}}],
            },
            log_raw=False,
        )

        with patch.object(DEFAULT_MESSAGE_LOG_FORMATTER, "format", return_value="formatted") as format_message:
            self.assertEqual(msg.formated_all(), "formatted")

        format_message.assert_called_once_with(msg, complete=True)

        with patch.object(DEFAULT_MESSAGE_LOG_FORMATTER, "format_segments", return_value="segments") as format_segments:
            self.assertEqual(msg.format_segments(complete=True), "segments")

        format_segments.assert_called_once_with(msg, complete=True)


if __name__ == "__main__":
    unittest.main()
