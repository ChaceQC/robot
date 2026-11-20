from __future__ import annotations

import json
import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import requests

from plugins.ai_talk.features.ai_talk import TalkController
from plugins.ai_talk.services import chat_client
from plugins.ai_talk.services.usage import TokenUsage
from plugins.ai_talk.sessions import state
from plugins.ai_talk.settings.config import MAX_AI_TALK, SYSTEM_PROMPT
from robot_core.application.background import BackgroundExecutor
from robot_core.security.permissions import Permission
from scripts import check_ai_talk_readiness as readiness


class ReadinessTests(unittest.TestCase):
    def test_database_check_preserves_old_schema_history_and_hides_unknown_settings(self):
        with tempfile.TemporaryDirectory(prefix="robot-ai-r5-") as directory:
            path = Path(directory) / "old.db"
            with sqlite3.connect(path) as connection:
                connection.execute("CREATE TABLE ai_sessions(user_id TEXT PRIMARY KEY, payload TEXT)")
                connection.execute("INSERT INTO ai_sessions VALUES (?, ?)", ("101", "private-history-sentinel"))
                connection.execute("CREATE TABLE kv_store(namespace TEXT, key TEXT, value TEXT)")
                connection.execute("INSERT INTO kv_store VALUES (?, ?, ?)", (
                    "ai_talk_settings", "global",
                    json.dumps({"mention_enabled": True, "api_key": "private-config-sentinel"}),
                ))
                connection.execute("INSERT INTO kv_store VALUES (?, ?, ?)", ("ai_talk_settings", "group:10", "{}"))
            connection.close()
            before = path.read_bytes()
            result = readiness.check_database(path)
            self.assertFalse(result["schema_ready"])
            self.assertEqual(result["missing_tables"], list(readiness.TABLES[1:]))
            self.assertTrue(result["global_settings"]["mention_enabled"])
            self.assertEqual(result["group_override_records"], 1)
            self.assertEqual(path.read_bytes(), before)
            output = json.dumps(result)
            self.assertNotIn("private-config-sentinel", output)
            self.assertNotIn("private-history-sentinel", output)

    def test_default_check_makes_no_network_request_or_database_and_does_not_print_credentials(self):
        with tempfile.TemporaryDirectory(prefix="robot-ai-r5-") as directory:
            path = Path(directory) / "missing.db"
            config = SimpleNamespace(database_path=path)
            environment = {
                "DS_API_KEY": "ds-credential-sentinel", "DS_BASE_URL": "https://ds.invalid/v1",
                "LUNA_KEY": "luna-credential-sentinel", "LUNA_URL": "https://luna.invalid/v1",
            }
            with (
                patch.dict(os.environ, environment, clear=True),
                patch.object(readiness, "Config", return_value=config),
                patch.object(readiness, "get_settings", return_value=(
                    "https://images.invalid/v1", "image-credential-sentinel", "gpt-image-2.5", 30,
                )),
                patch.object(chat_client, "get_client", side_effect=AssertionError("unexpected model request")),
                patch.object(requests, "post", side_effect=AssertionError("unexpected HTTP request")),
            ):
                result = readiness.collect_report()
            self.assertFalse(path.exists())
            self.assertFalse(result["network_probes"])
            for name in ("ds", "luna", "image_service", "napcat"):
                self.assertEqual(result[name]["status"], "not_probed")
            output = json.dumps(result)
            for hidden in (*environment.values(), "image-credential-sentinel", "https://images.invalid/v1"):
                self.assertNotIn(hidden, output)

    def test_probe_preserves_unknown_usage_and_never_treats_napcat_status_as_delivery(self):
        response = chat_client.StreamCompletion(
            {"content": ""}, "failed", None, 0.1, 0, "failed", TokenUsage(), "request_http_401",
        )
        with (
            patch.dict(os.environ, {"DS_API_KEY": "probe-credential-sentinel"}, clear=True),
            patch.object(chat_client, "get_client", return_value=Mock()),
            patch.object(chat_client, "stream_completion", return_value=response) as stream,
        ):
            result = readiness.check_provider("ds", probe=True)
        self.assertEqual(stream.call_count, 1)
        request = stream.call_args.args[1]
        self.assertEqual(request["input"], [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": "仅回复 OK。"},
        ])
        self.assertEqual(request["tool_choice"], "none")
        self.assertEqual(request["max_output_tokens"], 128)
        self.assertEqual(result["status"], "failed")
        self.assertIsNone(result["usage"]["input_tokens"])
        self.assertIsNone(result["usage"]["cache_hit_ratio"])
        self.assertEqual(result["usage"]["cache_covered_calls"], 0)

        config = SimpleNamespace(http_url="http://napcat.invalid", http_headers={"Authorization": "Bearer private-sentinel"})
        for data, status in (
            ({"online": True, "good": True}, "online"),
            ({"online": False, "good": True}, "offline"),
            ({"online": "true", "good": True}, "unconfirmed"),
        ):
            with self.subTest(status=status):
                reply = Mock(status_code=200)
                reply.json.return_value = {"status": "ok", "retcode": 0, "data": data, "message": "private-sentinel"}
                with patch.object(requests, "post") as post:
                    post.return_value.__enter__.return_value = reply
                    checked = readiness.check_napcat(config, probe=True)
                self.assertEqual(checked["status"], status)
                self.assertEqual(checked["delivery"], "not_tested")
                self.assertFalse(post.call_args.kwargs["allow_redirects"])
                self.assertNotIn("private-sentinel", json.dumps(checked))
        with patch.object(requests, "post", side_effect=requests.ConnectionError("private-sentinel")):
            checked = readiness.check_napcat(config, probe=True)
        self.assertEqual(checked["error_type"], "ConnectionError")
        self.assertEqual(checked["delivery"], "not_tested")
        self.assertNotIn("private-sentinel", json.dumps(checked))


class SessionCommandTests(unittest.TestCase):
    def setUp(self):
        storage = Mock()
        storage.get_value.return_value = {}
        self.send = Mock(return_value="receipt")
        background_executor = BackgroundExecutor()
        self.addCleanup(background_executor.shutdown)
        context = SimpleNamespace(
            storage=storage, reply=SimpleNamespace(send_message_once=self.send), Permission=Permission,
            background_executor=background_executor,
            bot=SimpleNamespace(
                permission_service=SimpleNamespace(
                    has_permission=lambda permission, user: permission != Permission.owner or user == "1",
                ),
            ),
        )
        with patch.object(state, "initialize_state"):
            self.controller = TalkController(context)

    def handle(self, command, *, user="101", group=None):
        msg = SimpleNamespace(
            is_message=True, user_id=user, self_id="900", is_group=group is not None, group_id=group,
            message_id="incoming", time=1700000000,
            messages=[{"type": "text", "data": {"text": f"#ds {command}"}}],
        )
        self.assertTrue(self.controller.matches(msg))
        self.controller.handle(msg)

    def test_history_group_only_prompts_and_private_sends_requester_history(self):
        history = {"messages": [{"role": "user", "content": "自己的历史"}]}
        with patch.object(state, "snapshot", return_value=history) as snapshot:
            self.handle("查看历史对话", group="10")
            snapshot.assert_not_called()
            self.send.assert_called_once_with(
                [("text", "请私聊机器人查看对话历史")], group_id="10", user_id=None, timeout=10.0,
            )
            self.send.reset_mock()
            self.handle("查看历史对话")
        snapshot.assert_called_once_with("101", include_count=False)
        self.send.assert_called_once()
        self.assertEqual(self.send.call_args.kwargs["user_id"], "101")
        self.assertIsNone(self.send.call_args.kwargs["group_id"])
        self.assertIn("自己的历史", repr(self.send.call_args.args[0]))

    def test_owner_has_unlimited_rounds_and_other_user_sees_remaining_count(self):
        with patch.object(state, "get_count", return_value=MAX_AI_TALK - 3) as get_count:
            self.handle("查看剩余轮次", user="1")
            get_count.assert_not_called()
            self.send.assert_called_once_with(
                [("text", "\n剩余对话次数：不限")], group_id=None, user_id="1", timeout=10.0,
            )
            self.send.reset_mock()
            self.handle("查看剩余轮次")
        get_count.assert_called_once_with("101")
        self.send.assert_called_once_with(
            [("text", "\n剩余对话次数：3")], group_id=None, user_id="101", timeout=10.0,
        )


if __name__ == "__main__":
    unittest.main()
