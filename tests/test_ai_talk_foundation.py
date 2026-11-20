from __future__ import annotations

import base64
import copy
import io
import json
import sqlite3
import subprocess
import tempfile
import threading
import time
import unittest
from contextlib import closing
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from PIL import Image

from robot_core.application.background import BackgroundExecutor
from robot_core.commands.models import CmdType
from robot_core.commands.router import CommandRouter
from robot_core.persistence.storage import SQLiteStorage
from robot_core.plugins.domain.models import PluginSpec
from robot_core.plugins.runtime.context import PluginContext
from robot_core.security.permissions import Permission
from robot_napcat.message import Message
from robot_napcat.message_parts.builder import MessageBuilder
from robot_napcat.reply_parts.planner import MessageSendPlanner
from robot_napcat.reply_parts.sending import NapCatMessageSenderMixin
from plugins._shared.ai_media.image_inputs import ImageInputError, read_image_bytes
from plugins._shared.ai_media.images import ImageStore, validate_image
from plugins._shared.ai_media.sending import MessageSender, ReplyTarget
from plugins.ai_talk.features.ai_talk import TalkController
from plugins.ai_talk.features import ai_talk, session_commands
from plugins.ai_talk.messaging.inputs import MessageSource, normalize_input, prepare_talk
from plugins.ai_talk.services import chat_client
from plugins.ai_talk.sessions import state
from plugins.ai_talk.settings.config import MAX_AI_TALK
from plugins.ai_talk.settings.runtime import TalkSettings, read_settings, save_settings


def text(value):
    return {"type": "text", "data": {"text": value}}


def mention(user="900"):
    return {"type": "at", "data": {"qq": user}}


def quoted(message_id, segments=None, sender="900", group="10"):
    data = {"id": message_id}
    if segments is not None:
        data["_resolved_message"] = {
            "message_id": message_id, "user_id": sender, "message": segments,
            "message_type": "group" if group else "private", "group_id": group,
        }
    return {"type": "reply", "data": data}


def message(value="", *, user="101", nickname=None, group="10", mid="incoming", parts=None):
    return Message({
        "self_id": "900", "post_type": "message", "message_type": "group" if group else "private",
        "user_id": user, "group_id": group, "message_id": mid, "time": 1700000000,
        "sender": {"user_id": user, "nickname": user if nickname is None else nickname},
        "message": parts if parts is not None else [text(value)],
        "raw_message": "raw CQ representation intentionally unused",
    }, log_raw=False)


def image_bytes(color="red", size=(3, 2)):
    stream = io.BytesIO()
    Image.new("RGB", size, color).save(stream, format="PNG")
    return stream.getvalue()


def image_segment(payload):
    return {"type": "image", "data": {"file": "base64://" + base64.b64encode(payload).decode("ascii")}}


def completion(value="answer", calls=None):
    result = {"role": "assistant", "content": value}
    if calls:
        result["tool_calls"] = calls
    return chat_client.StreamCompletion(
        result, "tool_calls" if calls else "stop", 0.01, 0.02, 1,
        tool_arguments={call["id"]: json.loads(call["function"]["arguments"]) for call in calls or ()},
    )


class FakeReply:
    def __init__(self):
        self.sent = []
        self.lock = threading.Lock()
        self.get_msg = Mock()
        self.request = Mock()

    def _send(self, kind, target, messages):
        with self.lock:
            mid = f"sent-{len(self.sent) + 1}"
            self.sent.append((kind, str(target), copy.deepcopy(messages), mid))
            return mid

    def send_group_msg(self, group_id, messages):
        return self._send("group", group_id, messages)

    def send_private_msg(self, user_id, messages):
        return self._send("private", user_id, messages)

    @staticmethod
    def data_of(response, default):
        return response.get("data", default)


class AiTalkFoundationTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="robot-ai-r1-")
        self.root = Path(self.temporary.name)
        self.storage = SQLiteStorage(self.root / "bot.db")
        self.background_executor = BackgroundExecutor()
        self.reply = FakeReply()
        self.denied = set()
        self.permissions = SimpleNamespace(
            can_execute=lambda msg: msg.user_id not in self.denied,
            has_permission=lambda permission, user: permission != Permission.owner or user == "1",
        )
        self.router = CommandRouter(self.permissions)
        bot = SimpleNamespace(
            storage=self.storage, reply=self.reply, background_executor=self.background_executor,
            command_router=self.router, permission_service=self.permissions,
        )
        plugin_root = Path("plugins/ai_talk")
        self.context = PluginContext(bot, PluginSpec("ai_talk", plugin_root, plugin_root / "main.py", {}, []))
        self.images = ImageStore(self.storage, self.reply, self.root / "images")
        self.controller = TalkController(self.context, image_store=self.images)
        with patch.object(ai_talk, "TalkController", return_value=self.controller), patch.object(
            chat_client, "warm_client", return_value=False,
        ):
            ai_talk.register(self.context)
        self.calls = []
        self.leases = []
        self.release_events = []
        self.call_lock = threading.Lock()
        self.client_patch = patch.object(chat_client, "get_client", return_value=Mock())
        self.stream_patch = patch.object(chat_client, "stream_completion", side_effect=self.record_completion)
        self.client_patch.start()
        self.stream = self.stream_patch.start()

    def tearDown(self):
        for event in self.release_events:
            event.set()
        for lease in self.leases:
            lease.cancel_event.set()
            lease.finished.wait(5)
        self.background_executor.shutdown()
        self.stream_patch.stop()
        self.client_patch.stop()
        self.storage.close()
        self.temporary.cleanup()

    def record_completion(self, client, request, **kwargs):
        with self.call_lock:
            self.calls.append(copy.deepcopy(request))
            index = len(self.calls)
        return completion(f"answer-{index}")

    def start(self, msg):
        matched = self.router.match(msg)
        if not matched:
            return None
        self.assertEqual(len(matched), 1)
        lease = matched[0].handler(msg)
        if lease:
            self.leases.append(lease)
        return lease

    def run_message(self, msg):
        lease = self.start(msg)
        self.assertIsNotNone(lease)
        self.assertTrue(lease.finished.wait(10), "conversation did not finish")
        return lease

    def indexed_reply(self, *, user="101", group="10", provider="luna", mid="old-reply", result="visible"):
        origin = MessageSource.from_message(message(user=user, group=group, mid="origin-" + mid))
        run_id = "run-" + mid
        self.assertTrue(self.storage.repositories.ai_run.create(
            run_id, origin.event_key, user, provider, origin.record(), 86400,
        ))
        self.storage.repositories.ai_run.update(
            run_id, status="completed", send_status="sent", reply_ids=[mid], result=result,
        )
        return run_id

    def image_run(self, user="101", mid="photo"):
        origin = MessageSource.from_message(message(user=user, mid=mid))
        run_id = "image-" + mid
        self.storage.repositories.ai_run.create(run_id, origin.event_key, user, "ds", origin.record(), 86400)
        return run_id, {**origin.record(), "segment_index": 0}

    def gate(self):
        entered = threading.Event()
        release = threading.Event()
        self.release_events.append(release)
        return entered, release

    def test_same_qq_cross_group_private_and_provider_preserves_history_and_target(self):
        for value, group, mid in (
            ("#ds 第一轮", "10", "one"), ("#luna 第二轮", "20", "two"), ("#ds 第三轮", None, "three"),
        ):
            self.run_message(message(value, group=group, mid=mid))
        self.assertEqual([(item[0], item[1]) for item in self.reply.sent], [
            ("group", "10"), ("group", "20"), ("private", "101"),
        ])
        self.assertEqual(list(self.storage.load_ai_sessions()), ["101"])
        self.assertEqual(state.snapshot("101")["cnt"], 3)
        self.assertEqual(self.calls[1]["input"][:len(self.calls[0]["input"])], self.calls[0]["input"])
        self.assertEqual(sum(item.get("role") == "user" for item in self.calls[2]["input"]), 3)

    def test_live_count_edit_changes_quota_and_is_used_at_settlement(self):
        self.run_message(message("#ds 第一轮", mid="quota-first"))
        entered, release = self.gate()

        def blocked(client, request, **kwargs):
            entered.set()
            self.assertTrue(release.wait(5))
            return self.record_completion(client, request)

        self.stream.side_effect = blocked
        count_sql = "SELECT cnt FROM ai_sessions WHERE user_id=?"
        set_count_sql = "UPDATE ai_sessions SET cnt=? WHERE user_id=?"
        with closing(sqlite3.connect(self.storage.database_path)) as editor:
            with editor:
                editor.execute(set_count_sql, (MAX_AI_TALK, "101"))
            self.start(message("#ds 查看剩余轮次", mid="quota-view"))
            self.assertIn("剩余对话次数：0", repr(self.reply.sent[-1]))
            self.assertIsNone(self.start(message("#ds 超出限额", mid="quota-rejected")))
            self.assertIn("已达到", repr(self.reply.sent[-1]))

            with editor:
                editor.execute(set_count_sql, (4, "101"))
            lease = self.start(message("#ds 再聊一轮", mid="quota-admitted"))
            self.assertIsNotNone(lease)
            self.assertTrue(entered.wait(5))
            self.assertEqual(editor.execute(count_sql, ("101",)).fetchone()[0], 4)
            with editor:
                editor.execute(set_count_sql, (5, "101"))
            release.set()
            self.assertTrue(lease.finished.wait(5))
            self.assertEqual(editor.execute(count_sql, ("101",)).fetchone()[0], 6)
            self.start(message("#ds 重置对话次数 101", user="1", mid="quota-reset"))
            self.assertEqual(editor.execute(count_sql, ("101",)).fetchone()[0], 0)

    def test_two_users_execute_concurrently_without_context_or_delivery_mix(self):
        entered = {user: threading.Event() for user in ("101", "202")}
        release = threading.Event()
        self.release_events.append(release)

        def blocked(client, request, **kwargs):
            user = request["extra_body"]["user_id"]
            self.record_completion(client, request)
            entered[user].set()
            self.assertTrue(release.wait(5))
            return completion("for-" + user)

        self.stream.side_effect = blocked
        a = self.start(message("#ds A-private-context", mid="a"))
        b = self.start(message("#ds B-private-context", user="202", mid="b"))
        self.assertTrue(all(event.wait(5) for event in entered.values()))
        release.set()
        self.assertTrue(a.finished.wait(5) and b.finished.wait(5))
        for user, other in (("101", "B-private-context"), ("202", "A-private-context")):
            self.assertNotIn(other, repr(state.snapshot(user)))
            self.assertEqual(state.snapshot(user)["cnt"], 1)

    def test_trigger_defaults_overrides_and_exact_mention_targets(self):
        settings = read_settings(self.storage, "10")
        self.assertTrue(settings.prefix_enabled)
        self.assertFalse(self.controller.matches(message(parts=[mention(), text("hello")])))
        save_settings(self.storage, {"mention_enabled": True, "default_provider": "luna"})
        self.assertEqual(self.controller._prepare(message(parts=[mention(), text("hello")])).decision.provider, "luna")
        for target in ("all", "901"):
            self.assertFalse(self.controller.matches(message(parts=[mention(target), text("hello")])))
        save_settings(self.storage, {"prefix_enabled": False, "mention_enabled": False}, group_id="10")
        self.assertFalse(self.controller.matches(message("#ds hello")))
        stop = message(parts=[quoted("ordinary"), text("#ds 停止")])
        self.assertTrue(self.controller.matches(stop))
        self.assertIsNone(self.start(stop))
        self.reply.get_msg.assert_not_called()
        self.assertTrue(self.controller.matches(message("#ds hello", group="20")))
        with self.assertRaises(ValueError):
            save_settings(self.storage, {"mention_enabled": "false"})

    def test_combined_trigger_and_repeated_source_run_once(self):
        self.indexed_reply()
        save_settings(self.storage, {"mention_enabled": True, "reply_enabled": True})
        incoming = message(mid="combined", parts=[
            quoted("old-reply", [text("visible")]), mention(), text("#ds 正文"),
        ])
        with (
            patch.object(ai_talk, "prepare_talk", wraps=prepare_talk) as prepare,
            patch.object(ai_talk, "read_settings", wraps=read_settings) as settings,
            patch.object(self.storage.repositories.ai_run, "find_reply", wraps=self.storage.repositories.ai_run.find_reply) as lookup,
            patch.object(self.permissions, "can_execute", wraps=self.permissions.can_execute) as guard,
        ):
            lease = self.run_message(incoming)
        prepare.assert_called_once()
        settings.assert_called_once_with(self.storage, "10")
        guard.assert_called_once_with(incoming)
        lookup.assert_called_once()
        self.assertEqual(self.storage.repositories.ai_run.get(lease.run_id)["provider"], "ds")
        self.assertIsNone(self.start(message(mid="combined", parts=incoming.messages)))
        self.assertEqual(self.stream.call_count, 1)
        self.assertEqual(len(self.reply.sent), 1)
        self.assertEqual(state.snapshot("101")["cnt"], 1)
        self.assertIn("extra_body", self.calls[0])

    def test_reply_owner_provider_and_other_user_only_imports_visible_result(self):
        self.indexed_reply(result="visible public answer")
        state.ai_message["101"] = {**state.default_user_state(), "messages": [
            {"role": "user", "content": "A-only private history"},
            {"role": "assistant", "content": "private answer"},
        ]}
        state.save_user_state("101")
        save_settings(self.storage, {"reply_enabled": True, "reply_others_enabled": True, "default_provider": "ds"})
        with patch.object(self.storage, "load_ai_sessions", wraps=self.storage.load_ai_sessions) as load:
            self.run_message(message(user="202", mid="quote-other", parts=[
                quoted("old-reply", [{"type": "forward", "data": {"id": "forward"}}]), text("解释一下"),
            ]))
            load.assert_not_called()
        self.assertIn("visible public answer", repr(self.calls[0]["input"]))
        self.assertNotIn("A-only private history", repr(self.calls[0]))
        self.assertEqual(self.calls[0]["extra_body"]["user_id"], "202")
        own = message(mid="quote-own", parts=[quoted("old-reply"), text("继续")])
        with patch.object(
            self.storage.repositories.ai_run, "find_reply", wraps=self.storage.repositories.ai_run.find_reply,
        ) as lookup:
            lease = self.run_message(own)
        lookup.assert_called_once()
        record = self.storage.repositories.ai_run.get(lease.run_id)
        self.assertEqual(record["provider"], "luna")
        self.assertIn("A-only private history", repr(self.calls[-1]["input"]))

    def test_unindexed_replies_other_commands_and_deep_quotes_do_not_hijack(self):
        save_settings(self.storage, {"mention_enabled": True, "reply_enabled": True, "reply_others_enabled": True})
        for parts in (
            [quoted("ordinary", [text("hello")], sender="202"), text("继续")],
            [quoted("old-bot-message", [text("hello")]), text("继续")],
            [mention(), text("#gpt draw")],
            [text("前一段"), mention(), text("#天气 上海")],
        ):
            self.assertFalse(self.controller.matches(message(parts=parts)))
        parts = [
            quoted("ordinary", [text("visible"), quoted("nested", [text("deep private history")])], sender="202"),
            mention(), text("#ds 解释"),
        ]
        self.run_message(message(parts=parts))
        self.assertIn("visible", repr(self.calls[0]))
        self.assertNotIn("deep private history", repr(self.calls[0]))

    def test_missing_reply_keeps_current_body_and_marks_missing(self):
        save_settings(self.storage, {"mention_enabled": True, "reply_enabled": True})
        self.reply.get_msg.return_value = {
            "message_type": "group", "group_id": "20", "message": [text("其他群的原消息")],
        }
        with patch.object(
            self.storage.repositories.ai_run, "find_reply", wraps=self.storage.repositories.ai_run.find_reply,
        ) as lookup:
            self.run_message(message(parts=[quoted("missing"), mention(), text("当前问题")]))
        lookup.assert_called_once()
        self.reply.get_msg.assert_called_once_with("missing")
        content = repr(self.calls[0]["input"])
        self.assertIn("当前问题", content)
        self.assertIn("内容缺失", content)
        self.assertNotIn("其他群的原消息", content)

    def test_global_permissions_and_provider_blacklist_cover_new_triggers(self):
        save_settings(self.storage, {"mention_enabled": True, "default_provider": "luna"})
        self.storage.set_feature_item(session_commands.LUNA_BLACK_GROUP_NAMESPACE, "10")
        self.assertIsNone(self.start(message(parts=[mention(), text("hello")])))
        self.denied.add("202")
        self.assertIsNone(self.start(message("#ds denied", user="202", group="20")))
        self.assertEqual(self.stream.call_count, 0)
        self.assertEqual(self.storage._conn.execute("SELECT count(*) FROM ai_runs").fetchone()[0], 0)

    def test_router_checks_owner_once_and_other_plugin_commands_stay_with_their_plugin(self):
        save_settings(self.storage, {"mention_enabled": True, "reply_enabled": True})
        owner_check = Mock(wraps=self.permissions.has_permission)
        with patch.object(self.permissions, "has_permission", owner_check):
            self.assertIsNone(self.start(message("#ds 添加群黑名单 20", mid="denied-admin")))
            owner_check.assert_called_once_with(Permission.owner, "101")
            self.assertEqual(self.reply.sent, [])
            self.assertFalse(session_commands.is_group_blacklisted("ds", "20"))
            owner_check.reset_mock()
            self.assertIsNone(self.start(message("#ds 添加群黑名单 20", user="1", mid="owner-admin")))
            owner_check.assert_called_once_with(Permission.owner, "1")
        self.assertEqual(len(self.reply.sent), 1)
        self.assertTrue(session_commands.is_group_blacklisted("ds", "20"))

        received = []
        self.router.add(CmdType.text, received.append, "#gpt", Permission.users, plugin="gpt_image")
        incoming = message(parts=[mention(), quoted("prior"), text("#gpt hello")])
        with (
            patch.object(ai_talk, "prepare_talk", wraps=prepare_talk) as prepare,
            patch.object(ai_talk, "read_settings", wraps=read_settings) as settings,
        ):
            self.assertIsNone(self.start(incoming))
        prepare.assert_called_once()
        settings.assert_not_called()
        self.assertEqual(received, [incoming])

    def test_busy_user_has_no_partial_history_or_extra_charge(self):
        entered, release = self.gate()

        def blocked(client, request, **kwargs):
            self.record_completion(client, request)
            entered.set()
            self.assertTrue(release.wait(5))
            return completion()

        self.stream.side_effect = blocked
        incoming = message("#ds first", mid="first")
        lease = self.start(incoming)
        self.assertTrue(entered.wait(5))
        self.assertIsNone(self.start(incoming))
        self.assertEqual(self.stream.call_count, 1)
        before = state.snapshot("101")
        incoming._fields.group_id = "changed-after-start"
        self.assertIsNone(self.start(message("#luna second", group=None, mid="busy")))
        self.assertEqual(state.snapshot("101"), before)
        release.set()
        self.assertTrue(lease.finished.wait(5))
        self.assertEqual(self.reply.sent[-1][1], "10")
        self.assertEqual(state.snapshot("101")["cnt"], 1)

    def test_stop_then_new_request_old_worker_cannot_release_new_lease_or_run_tools(self):
        entered_old, release_old = self.gate()
        entered_new, release_new = self.gate()

        def blocked(client, request, **kwargs):
            is_old = "old-question" in repr(request["input"])
            entered, release = (entered_old, release_old) if is_old else (entered_new, release_new)
            entered.set()
            self.assertTrue(release.wait(5))
            if is_old:
                return completion(None, [{"id": "call", "function": {"name": "now_time", "arguments": "{}"}}])
            return completion("new-answer")

        self.stream.side_effect = blocked
        old = self.start(message("#ds old-question", mid="old"))
        self.assertTrue(entered_old.wait(5))
        self.start(message("#luna 停止", group=None, mid="stop"))
        new = self.start(message("#luna new-question", group="20", mid="new"))
        self.assertTrue(entered_new.wait(5))
        with patch("plugins.ai_talk.services.tool_functions.now_time") as tool:
            release_old.set()
            self.assertTrue(old.finished.wait(5))
            tool.assert_not_called()
        self.assertTrue(state.is_current(new))
        self.assertIsNone(self.start(message("#ds third", mid="still-busy")))
        release_new.set()
        self.assertTrue(new.finished.wait(5))
        self.assertNotIn("old-question", repr(state.snapshot("101")))
        self.assertEqual(self.storage.repositories.ai_run.get(old.run_id)["status"], "cancelled")

    def test_clear_cancels_work_and_rejects_other_user_target(self):
        entered, release = self.gate()
        self.stream.side_effect = lambda *args, **kwargs: (entered.set(), release.wait(5), completion("stale"))[-1]
        lease = self.start(message("#ds old-question", mid="old"))
        self.assertTrue(entered.wait(5))
        self.start(message("#ds 清空对话记录 101", user="202", mid="unauthorized"))
        self.assertTrue(state.is_current(lease))
        self.start(message("#luna 清空对话记录", group=None, mid="clear"))
        release.set()
        self.assertTrue(lease.finished.wait(5))
        self.assertEqual(state.snapshot("101")["messages"], state.default_user_state()["messages"])
        self.assertFalse(any("stale" in repr(item) for item in self.reply.sent))
        self.stream.side_effect = self.record_completion
        self.run_message(message("#ds fresh", mid="fresh"))
        self.assertEqual(state.snapshot("101")["cnt"], 1)
        self.start(message("#ds 清空对话记录 101", user="1", mid="owner-clear"))
        self.assertEqual(state.snapshot("101")["cnt"], 0)

    def test_history_view_shows_only_legacy_and_current_message_bodies(self):
        state.ai_message["101"] = {**state.default_user_state(), "messages": [
            {"role": "user", "content": "**旧正文**"},
            {"role": "assistant", "content": "**旧回答**"},
            {"role": "user", "content": [
                {"type": "text", "text": "旧图文正文"}, {"type": "image_ref", "image_id": "private-id", "index": 1},
            ]},
            {"role": "user", "trigger": "mention", "content": [
                {"type": "text", "text": "[本轮元信息；随消息固定保存]\n发言者 QQ：101；来源：group/10"},
                {"type": "text", "text": "旧引用材料"},
                {"type": "text", "text": "[当前用户正文]\n旧结构化正文"},
            ]},
            {"role": "user", "content": "[本轮执行状态] 不再新增工具。"},
            {"role": "user", "content": [{"type": "text", "text": "图像工具资料"}], "_context_supplement": True},
        ]}
        self.run_message(message(mid="new-question", nickname="小雨", parts=[
            text("#ds 早上好，"), quoted("prior", [text("新引用材料")], sender="202"), text("查一下近日湖北武汉的天气"),
        ]))
        metadata = self.calls[0]["input"][-1]["content"][0]["text"]
        self.assertIn('QQ 昵称："小雨"', metadata)
        self.assertNotIn("本轮元信息", metadata)

        session_commands.show_history(ReplyTarget.from_message(message(group=None)), self.controller.sender)
        scope, recipient, nodes, _ = self.reply.sent[-1]
        self.assertEqual((scope, recipient), ("private", "101"))
        self.assertEqual([node["data"]["content"][0]["data"]["text"] for node in nodes], [
            "**旧正文**", "旧回答", "旧图文正文", "旧结构化正文", "早上好，查一下近日湖北武汉的天气", "answer-1",
        ])

    def test_delivery_failure_preserves_result_and_releases_state_even_if_notice_fails(self):
        self.reply.send_group_msg = Mock(side_effect=RuntimeError("simulated transport failure"))
        lease = self.run_message(message("#ds question"))
        run = self.storage.repositories.ai_run.get(lease.run_id)
        self.assertEqual((run["status"], run["send_status"], run["result"]), ("completed", "unknown", "answer-1"))
        self.assertFalse(state.is_current(lease))
        self.assertEqual(state.snapshot("101")["cnt"], 1)
        self.assertEqual(run["reply_ids"], [])

    def test_qq_answer_renders_model_markdown_as_plain_text(self):
        answer = (
            "**武汉近日天气 **\n\n"
            "当前国际现货黄金价为 **3780.46 美元/盎司**。\n\n"
            "| 日期 | 天气 |\n| --- | --- |\n| 18日 | 小雨 |\n\n"
            "来源：[新浪](https://example.com)\n\n"
            "```python\nf(**kwargs)\n```"
        )
        self.controller.sender.send_answer(ReplyTarget.from_message(message()), answer)
        self.assertEqual(self.reply.sent[-1][2][-1], ("text", (
            "\n以下回答来自deepseek，请自主甄别！\n"
            "武汉近日天气\n\n"
            "当前国际现货黄金价为 3780.46 美元/盎司。\n\n"
            "日期　天气\n18日　小雨\n\n"
            "来源：新浪（https://example.com）\n\n"
            "f(**kwargs)"
        )))

    def test_long_answer_uses_forward_planner_and_returns_actual_message_id(self):
        class Transport(NapCatMessageSenderMixin):
            pass

        transport = Transport()
        transport.message_send_planner = MessageSendPlanner(MessageBuilder(self_id="900"))
        transport.request = Mock(return_value={"data": {"message_id": "forward-message-id"}})
        sender = MessageSender(transport)
        result = sender.send_answer(ReplyTarget.from_message(message()), "长回答" * 600)
        self.assertEqual(result, "forward-message-id")
        args, kwargs = transport.request.call_args
        self.assertEqual(args[0], "/send_group_forward_msg")
        self.assertEqual(args[1]["group_id"], "10")
        self.assertTrue(all(item["type"] == "node" for item in args[1]["messages"]))

    def test_plain_text_survives_optional_cache_maintenance_failure(self):
        save_settings(self.storage, {"image_generation_enabled": True})
        with (
            patch.object(self.images, "cleanup", side_effect=OSError("cache locked")),
            patch("plugins.ai_talk.services.executor.GenerationService") as generation,
        ):
            lease = self.run_message(message("#ds hello"))
        generation.assert_not_called()
        self.assertEqual(self.storage.repositories.ai_run.get(lease.run_id)["status"], "completed")
        self.assertEqual(state.snapshot("101")["cnt"], 1)

    def test_capacity_and_model_failure_do_not_leave_busy_state_or_expose_error_body(self):
        entered, release = self.gate()
        save_settings(self.storage, {"max_active_requests": 1})
        self.stream.side_effect = lambda *args, **kwargs: (entered.set(), release.wait(5), completion())[-1]
        lease = self.start(message("#ds held", mid="held"))
        self.assertTrue(entered.wait(5))
        self.assertIsNone(self.start(message("#ds overflow", user="202", mid="overflow")))
        self.assertEqual(state.snapshot("202")["cnt"], 0)
        release.set()
        self.assertTrue(lease.finished.wait(5))

        incoming = message("#ds pool refusal", user="202", mid="pool-refusal")
        with patch.object(self.background_executor, "submit", return_value=None):
            self.assertIsNone(self.start(incoming))
        rejected = self.storage._conn.execute(
            "SELECT status, send_status, error_code FROM ai_runs WHERE source_key = ?",
            (MessageSource.from_message(incoming).event_key,),
        ).fetchone()
        self.assertEqual(tuple(rejected), ("failed", "skipped", "capacity"))
        self.assertIn("本次未扣次数", repr(self.reply.sent[-1]))
        self.assertEqual(state.snapshot("202")["cnt"], 0)

        self.stream.side_effect = RuntimeError("sensitive-provider-error-value")
        failed = self.run_message(message("#ds fail", user="202", mid="failed"))
        self.assertFalse(state.is_current(failed))
        self.assertEqual(state.snapshot("202")["cnt"], 0)
        self.assertNotIn("sensitive-provider-error-value", repr(self.reply.sent))

    def test_native_images_keep_order_ownership_and_followup_content(self):
        save_settings(self.storage, {"image_input_providers": ["ds", "luna"]})
        red, blue = image_bytes(), image_bytes("blue")
        self.reply.get_msg.return_value = {
            "message_type": "group", "group_id": 10, "sender": {"user_id": 202},
            "message": [text("引用图片说明"), image_segment(blue)],
        }
        incoming = message(mid="pictures", parts=[
            text("#ds 比较"), image_segment(red), mention(),
            quoted("public-photo"), text("再解释"),
        ])
        self.assertTrue(self.controller.matches(incoming))
        self.reply.get_msg.assert_not_called()
        self.run_message(incoming)
        self.reply.get_msg.assert_called_once_with("public-photo")
        blocks = [part for item in self.calls[0]["input"] if isinstance(item.get("content"), list) for part in item["content"]]
        urls = [part["image_url"] for part in blocks if part["type"] == "input_image"]
        self.assertEqual([base64.b64decode(url.split(",", 1)[1]) for url in urls], [red, blue])
        content = repr(blocks)
        self.assertIn("发送者 QQ 202", content)
        self.assertLess(content.index("比较"), content.index("引用图片说明"))
        self.assertLess(content.index("引用图片说明"), content.index("再解释"))
        history = state.snapshot("101")
        self.assertNotIn("base64", repr(history))
        self.assertNotIn(str(self.root), repr(history))
        self.assertEqual({row[0] for row in self.storage._conn.execute("SELECT user_id FROM ai_images")}, {"101"})
        self.run_message(message("#luna 第二张呢", group=None, mid="followup"))
        blocks2 = [part for item in self.calls[1]["input"] if isinstance(item.get("content"), list) for part in item["content"]]
        self.assertEqual([part["image_url"] for part in blocks2 if part["type"] == "input_image"], urls)

    def test_text_followups_keep_paired_history_without_available_images(self):
        settings = TalkSettings(image_input_providers=("ds",))
        save_settings(self.storage, {"image_input_providers": ["ds"]})
        run_id, source = self.image_run(mid="old-photo")
        image_id = self.images.capture("101", image_segment(image_bytes()), source, run_id, settings, lambda: None)
        self.storage.repositories.ai_image.expire(image_id)
        self.reply.get_msg.return_value = None
        history = state.default_user_state()
        history["messages"].extend([
            {"role": "user", "content": [
                {"type": "text", "text": "旧图片说明"}, {"type": "image_ref", "image_id": image_id},
            ]},
            {"role": "assistant", "tool_calls": [
                {"id": "old-call", "function": {"name": "now_time", "arguments": "{}"}},
            ]},
            {"role": "tool", "tool_call_id": "old-call", "content": "旧工具结果"},
            {"role": "assistant", "content": "旧回答"},
        ])
        state.ai_message["101"] = history
        before = copy.deepcopy(history["messages"])

        self.run_message(message("#luna 继续讨论", group=None, mid="text-only"))
        self.reply.get_msg.assert_not_called()
        self.run_message(message("#ds 继续讨论", mid="expired-photo"))
        self.reply.get_msg.assert_called_once_with("old-photo")

        self.assertEqual(len(self.calls), 2)
        for request, reason in zip(self.calls, ("当前入口未启用看图", "无法读取图片内容")):
            items = request["input"]
            self.assertEqual(items[1]["content"], [
                {"type": "input_text", "text": "旧图片说明"},
                {"type": "input_text", "text": f"[历史图片不可用：{reason}。]"},
            ])
            self.assertEqual(items[2:4], [
                {"type": "function_call", "call_id": "old-call", "name": "now_time", "arguments": "{}"},
                {"type": "function_call_output", "call_id": "old-call", "output": "旧工具结果"},
            ])
            self.assertEqual(items[4], {"role": "assistant", "content": "旧回答"})
        self.assertEqual(state.snapshot("101")["messages"][:len(before)], before)
        self.assertEqual(state.snapshot("101")["cnt"], 2)

    def test_current_attached_or_quoted_image_still_requires_image_capability(self):
        state.ai_message["101"] = {**state.default_user_state(), "messages": [
            {"role": "user", "content": "old"}, {"role": "assistant", "content": "kept"},
        ]}
        self.storage.save_ai_session("101", {**state.ai_message["101"], "cnt": 4})
        before = copy.deepcopy(state.ai_message["101"]["messages"])
        photo = image_segment(image_bytes())
        with patch.object(self.images, "capture", wraps=self.images.capture) as capture:
            for mid, part in (("attached", photo), ("quoted", quoted("public-photo", [photo]))):
                self.run_message(message(mid=mid, parts=[text("#ds 看图"), part]))
                self.assertIn("请由管理员配置支持图文的入口", repr(self.reply.sent[-1]))
            capture.assert_not_called()
        self.assertEqual(self.stream.call_count, 0)
        self.assertEqual(state.snapshot("101")["messages"], before)
        self.assertEqual(state.snapshot("101")["cnt"], 4)

    def test_image_ids_cannot_cross_users_but_real_public_reference_can_share_bytes(self):
        settings = TalkSettings()
        a_run, origin = self.image_run(mid="a-photo")
        payload = image_segment(image_bytes())
        a = self.images.capture("101", payload, origin, a_run, settings, lambda: None)
        b_run, b_origin = self.image_run("202", "b-photo")
        with self.assertRaises(ImageInputError):
            self.images.resolve(a, "202", b_run, settings, lambda: None)
        self.reply.get_msg.assert_not_called()
        b = self.images.capture("202", payload, b_origin, b_run, settings, lambda: None)
        self.assertNotEqual(a, b)
        self.assertEqual(
            self.storage.repositories.ai_image.get(a, "101")["cache_path"],
            self.storage.repositories.ai_image.get(b, "202")["cache_path"],
        )

    def test_image_limits_decode_timeout_and_missing_dependency_are_bounded(self):
        payload = image_bytes()
        with self.assertRaises(ImageInputError):
            read_image_bytes(self.reply, image_segment(payload), max_bytes=10)
        with self.assertRaises(ImageInputError):
            validate_image(payload, replace(TalkSettings(), max_image_pixels=1))
        with self.assertRaises(ImageInputError):
            validate_image(b"\x89PNG\r\n\x1a\nbroken", TalkSettings())
        with patch("plugins._shared.ai_media.images.importlib.util.find_spec", return_value=None):
            with self.assertRaisesRegex(ImageInputError, "Pillow"):
                validate_image(payload, TalkSettings())
        with patch("plugins._shared.ai_media.images.subprocess.run", side_effect=subprocess.TimeoutExpired("decoder", 1)):
            with self.assertRaisesRegex(ImageInputError, "超时"):
                validate_image(payload, TalkSettings())
        incoming = message(parts=[text("#ds 看图"), *[image_segment(payload)] * 5])
        prepared = prepare_talk(incoming, TalkSettings, self.storage.repositories.ai_run.find_reply)
        with self.assertRaisesRegex(ValueError, "最多"):
            normalize_input(incoming, prepared, self.controller.reply_resolver)
        with self.assertRaises(ImageInputError):
            read_image_bytes(self.reply, {"type": "image", "data": {"file": str(self.root / "private.png")}})
        self.reply.request.assert_not_called()

    def test_cache_cleanup_protects_active_pending_then_restores_expired_from_real_source(self):
        settings = TalkSettings()
        run_id, origin = self.image_run()
        payload = image_bytes()
        image_id = self.images.capture("101", image_segment(payload), origin, run_id, settings, lambda: None)
        record = self.storage.repositories.ai_image.get(image_id, "101")
        path = self.images.root / record["cache_path"]
        now = time.time()
        self.storage._conn.execute("UPDATE ai_images SET expires_at=?", (now - 1,))
        self.storage._conn.commit()
        self.images.cleanup(settings, now=now, force=True)
        self.assertTrue(path.exists())
        self.storage.repositories.ai_run.update(run_id, status="completed", send_status="pending")
        self.images.cleanup(settings, now=now, force=True)
        self.assertTrue(path.exists())
        self.storage.repositories.ai_run.update(run_id, send_status="failed")
        self.images.cleanup(settings, now=now, force=True)
        self.assertFalse(path.exists())
        next_run, _ = self.image_run(mid="restore")
        self.reply.get_msg.return_value = {"message_type": "group", "group_id": "10", "message": [image_segment(payload)]}
        block = self.images.resolve(image_id, "101", next_run, settings, lambda: None)
        self.assertEqual(base64.b64decode(block["image_url"].split(",", 1)[1]), payload)
        self.reply.get_msg.assert_called_once_with("photo")
        self.assertTrue(path.exists())

    def test_schema_upgrade_and_recovery_keep_old_completed_history(self):
        old_path = self.root / "old.db"
        old = sqlite3.connect(old_path)
        old.execute("""CREATE TABLE ai_sessions(
            user_id TEXT PRIMARY KEY, cnt INTEGER, sent INTEGER, received INTEGER,
            messages BLOB NOT NULL, updated_at REAL NOT NULL)""")
        complete = [{"role": "system", "content": "old system"}, {"role": "user", "content": "old"},
                    {"role": "assistant", "content": "kept"}]
        incomplete = complete + [{"role": "user", "content": "unfinished"}, {
            "role": "assistant", "tool_calls": [{"id": "call", "function": {"name": "now_time", "arguments": "{}"}}],
        }, {"role": "tool", "tool_call_id": "call", "content": "partial"}]
        for user, history in (("101", complete), ("202", incomplete)):
            old.execute("INSERT INTO ai_sessions VALUES(?, 1, 1, 2, ?, 0)", (user, SQLiteStorage.dumps(history)))
        old.commit()
        old.close()
        upgraded = SQLiteStorage(old_path)
        try:
            upgraded.init_schema()
            origin = MessageSource.from_message(message(mid="interrupted"))
            upgraded.repositories.ai_run.create("interrupted", origin.event_key, "101", "ds", origin.record(), 86400)
            state.initialize_state(upgraded)
            self.assertEqual(upgraded.repositories.ai_run.get("interrupted")["status"], "interrupted")
            self.assertFalse(upgraded.repositories.ai_run.create(
                "replayed", origin.event_key, "101", "ds", origin.record(), 86400,
            ))
            self.assertEqual(state.snapshot("101")["messages"], complete)
            restored = state.snapshot("202")["messages"]
            self.assertEqual(restored[:len(complete)], complete)
            self.assertIn("unfinished", repr(restored))
            self.assertIn("partial", repr(restored))
            self.assertEqual(state.snapshot("202")["cnt"], 1)
            from plugins.ai_talk.services.context import select_context
            select_context(restored, TalkSettings())
            self.assertEqual({row[1] for row in upgraded._conn.execute("PRAGMA table_info(ai_sessions)")},
                             {"user_id", "cnt", "sent", "received", "messages", "updated_at"})
            self.assertEqual(upgraded._conn.execute("SELECT count(*) FROM ai_sessions").fetchone()[0], 2)
        finally:
            upgraded.close()

    def test_shared_image_reader_preserves_input_bytes(self):
        red, blue = image_bytes(), image_bytes("blue")
        contents = [read_image_bytes(self.reply, image_segment(payload)) for payload in (red, blue)]
        self.assertEqual(contents, [red, blue])


class StreamCancellationTests(unittest.TestCase):
    def test_cancel_closes_stream_and_prevents_later_model_call(self):
        cancel = threading.Event()

        def events():
            yield SimpleNamespace(type="response.output_text.delta", delta="first")
            cancel.set()
            yield SimpleNamespace(type="response.output_text.delta", delta="stale")

        stream = Mock()
        stream.__iter__ = Mock(return_value=events())
        client = SimpleNamespace(responses=SimpleNamespace(create=Mock(return_value=stream)))
        with self.assertRaises(InterruptedError):
            chat_client.stream_completion(client, {"input": []}, cancel_event=cancel)
        stream.close.assert_called_once()
        with self.assertRaises(InterruptedError):
            chat_client.stream_completion(client, {"input": []}, cancel_event=cancel)
        client.responses.create.assert_called_once()


if __name__ == "__main__":
    unittest.main()
