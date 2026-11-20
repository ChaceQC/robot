from __future__ import annotations

import base64
import copy
import json
import re
import sqlite3
import threading
import time
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import requests

from plugins._shared.ai_media import generation, image_generator
from plugins._shared.ai_media.image_inputs import ImageInputError
from plugins._shared.ai_media.sending import DeliveryError, ReplyTarget
from plugins.ai_talk.messaging.inputs import MessageSource, prepare_talk
from plugins.ai_talk.services import executor
from plugins.ai_talk.services.tool_registry import TOOL_SPECS, ToolFailure, ToolRegistry
from plugins.ai_talk.sessions import state
from plugins.ai_talk.settings.runtime import TalkSettings, save_settings
from plugins.gpt_image.features.gpt_image import ImageCommandController
from plugins._shared.ai_media.generation import GenerationError
from robot_terminal.services.table_service.crud import TerminalTableCrudService
from robot_terminal.services.table_service.schema import TerminalTableSchemaGuard
from tests import test_ai_talk_foundation as fixtures
from tests.test_ai_talk_r3 import call


def image_arguments(prompt="画一只蓝色小鸟", *, image_ids=None, regenerate=False):
    arguments = {"prompt": prompt, "regenerate": regenerate}
    if image_ids is not None:
        arguments["image_ids"] = image_ids
    return arguments


def request_images(request):
    return [part["image_url"] for item in request["input"] if isinstance(item.get("content"), list)
            for part in item["content"] if part.get("type") == "input_image"]


class ImageGenerationTests(unittest.TestCase):
    record_completion = fixtures.AiTalkFoundationTests.record_completion
    start = fixtures.AiTalkFoundationTests.start
    run_message = fixtures.AiTalkFoundationTests.run_message
    gate = fixtures.AiTalkFoundationTests.gate
    image_run = fixtures.AiTalkFoundationTests.image_run

    def setUp(self):
        fixtures.AiTalkFoundationTests.setUp(self)
        save_settings(self.storage, {"image_generation_enabled": True, "image_input_providers": ["ds", "luna"]})
        self.upstream_calls = []
        self.output = fixtures.image_bytes("blue")
        self.config_patch = patch.object(generation.image_config, "get_settings", return_value=(
            "https://images.invalid/v1", "unit-test-only", "gpt-image-2.5", 30,
        ))
        self.image_config = self.config_patch.start()
        self.upstream_patch = patch.object(generation, "generate_images", side_effect=self.generated)
        self.upstream = self.upstream_patch.start()
        self.gpt = ImageCommandController(self.context, image_store=self.images)

    def tearDown(self):
        fixtures.AiTalkFoundationTests.tearDown(self)
        self.upstream_patch.stop()
        self.config_patch.stop()

    def generated(self, **kwargs):
        self.upstream_calls.append({
            "prompt": kwargs["prompt"], "model": kwargs["model"], "base_url": kwargs["base_url"],
            "inputs": [Path(path).read_bytes() for path in kwargs["input_images"]],
            "timeout": kwargs["timeout_seconds"],
        })
        return [base64.b64encode(self.output).decode("ascii")]

    def responses(self, *responses):
        pending = list(responses)

        def respond(client, request, **kwargs):
            self.calls.append(copy.deepcopy(request))
            return pending.pop(0)

        self.stream.side_effect = respond

    def run_gpt(self, msg):
        future = self.gpt.handle(msg)
        if future is not None:
            future.result(timeout=10)
        return future

    def operations(self, user="101"):
        rows = self.storage._conn.execute(
            "SELECT operation_id FROM ai_image_operations WHERE user_id=? ORDER BY created_at", (user,),
        ).fetchall()
        return [self.storage.repositories.image_operation.get(row[0], user) for row in rows]

    def wait_for(self, predicate):
        deadline = time.monotonic() + 5
        while time.monotonic() < deadline:
            if predicate():
                return
            time.sleep(0.01)
        self.fail("controlled operation did not finish")

    def test_text_generation_reuses_duplicate_and_returns_native_image_to_followup(self):
        arguments = image_arguments()
        self.responses(
            fixtures.completion(None, [call("generate_image", arguments, "one"), call("generate_image", arguments, "two")]),
            fixtures.completion("图片已生成。"), fixtures.completion("继续解释图片。"),
        )
        operations = self.storage.repositories.image_operation
        with patch.object(operations, "recover", wraps=operations.recover) as recover:
            first = self.run_message(fixtures.message("#ds 画一只蓝色小鸟", mid="generate"))
        recover.assert_not_called()  # 独立入口已初始化；首次对话生图不重复恢复。
        record = self.storage.repositories.ai_run.get(first.run_id)
        self.assertEqual((record["status"], record["send_status"]), ("completed", "sent"))
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)
        self.assertEqual(self.upstream_calls[0]["model"], "gpt-image-2.5")
        self.assertEqual(self.upstream_calls[0]["inputs"], [])
        self.assertTrue({"generate_image", "edit_image"}.issubset(tool["name"] for tool in self.calls[0]["tools"]))
        self.assertIn("本轮已提供图片工具：generate_image", self.calls[0]["input"][0]["content"])
        self.assertEqual(len(request_images(self.calls[1])), 1)
        self.run_message(fixtures.message("#luna 刚才那张图是什么颜色", group=None, mid="followup"))
        self.assertEqual(request_images(self.calls[1]), request_images(self.calls[2]))
        self.assertEqual(self.calls[1]["input"][:len(self.calls[0]["input"])], self.calls[0]["input"])
        self.assertNotIn("base64", repr(state.snapshot("101")["messages"]))
        self.assertNotIn("unit-test-only", repr(record))
        self.assertEqual(len(record["checkpoint"]["result_images"]), 1)

    def test_single_and_multiple_edits_keep_selected_source_order(self):
        sources = [fixtures.image_bytes("red"), fixtures.image_bytes("green")]
        for count in (1, 2):
            with self.subTest(count=count):
                def respond(client, request, **kwargs):
                    self.calls.append(copy.deepcopy(request))
                    if any(item.get("type") == "function_call_output" for item in request["input"]):
                        return fixtures.completion("已按要求修改。")
                    ids = re.findall(r"编辑引用 ([0-9a-f]{32})", repr(request["input"]))
                    return fixtures.completion(None, [call("edit_image", image_arguments(
                        "把图片改成水彩风格", image_ids=list(reversed(ids)),
                    ))])

                self.stream.side_effect = respond
                lease = self.run_message(fixtures.message(user=str(100 + count), mid=f"edit-{count}", parts=[
                    fixtures.text("#ds 将这些图片改成水彩风格"),
                    *(fixtures.image_segment(value) for value in sources[:count]),
                ]))
                self.assertEqual(self.upstream_calls[-1]["inputs"], list(reversed(sources[:count])))
                self.assertEqual(len(request_images(self.calls[-1])), count + 1)
                self.assertEqual(self.storage.repositories.ai_run.get(lease.run_id)["send_status"], "sent")

    def test_image_count_overflow_is_explicit_and_confirmed_generation_is_delivered(self):
        save_settings(self.storage, {
            "image_generation_enabled": True, "image_input_providers": ["ds"], "max_images": 1,
        })
        self.responses(fixtures.completion(None, [call("generate_image", image_arguments())]))
        lease = self.run_message(fixtures.message(mid="image-count", parts=[
            fixtures.text("#ds 另外生成一张图片"), fixtures.image_segment(fixtures.image_bytes()),
        ]))
        record = self.storage.repositories.ai_run.get(lease.run_id)
        self.assertEqual((record["status"], record["send_status"]), ("completed", "sent"))
        self.assertEqual(record["checkpoint"]["stop_reason"], "image_count_limit")
        self.assertIn("图片数量为 2 张，超过上限 1 张", record["result"])
        self.assertNotIn("剩余上下文不足", record["result"])
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)

    def test_gpt_new_events_generate_again_for_same_prompt_and_source(self):
        first = fixtures.message("#gpt 画一只蓝色小鸟", mid="gpt-first")
        self.run_gpt(first)
        original = self.operations()[0]
        reply_id = original["delivery"]["message_ids"][0]
        self.run_gpt(fixtures.message("#gpt 画一只蓝色小鸟", mid="gpt-second"))
        self.assertIsNone(self.run_gpt(first))
        self.assertEqual(self.upstream.call_count, 2)
        self.assertEqual(len(self.operations()), 2)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 2)

        edit = fixtures.message(mid="gpt-edit-first", parts=[
            fixtures.quoted(reply_id), fixtures.text("#gpt 改成水彩风格"),
        ])
        self.run_gpt(edit)
        self.run_gpt(fixtures.message(mid="gpt-edit-second", parts=[
            fixtures.quoted(reply_id), fixtures.text("#gpt 改成水彩风格"),
        ]))
        self.assertIsNone(self.run_gpt(edit))
        self.assertEqual(self.upstream.call_count, 4)
        self.assertEqual([call["inputs"] for call in self.upstream_calls], [[], [], [self.output], [self.output]])
        operations = self.operations()
        self.assertEqual(len({operation["operation_id"] for operation in operations}), 4)
        self.assertTrue(all(operation["status"] == "completed" for operation in operations))
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 4)

    def test_quote_generated_result_uses_cache_and_only_imports_visible_image_for_other_user(self):
        state.ai_message["101"] = {**state.default_user_state(), "messages": [{"role": "user", "content": "private-history-sentinel"}]}
        self.run_gpt(fixtures.message("#gpt 画一只蓝色小鸟", mid="gpt-first"))
        operation = self.operations()[0]
        reply_id = operation["delivery"]["message_ids"][0]
        self.reply.get_msg.side_effect = AssertionError("published cache must not refetch")

        def respond(client, request, **kwargs):
            self.calls.append(copy.deepcopy(request))
            if any(item.get("type") == "function_call_output" for item in request["input"]):
                return fixtures.completion("已修改引用的图片。")
            ids = re.findall(r"编辑引用 ([0-9a-f]{32})", repr(request["input"]))
            return fixtures.completion(None, [call("edit_image", image_arguments("改成绿色", image_ids=ids))])

        self.stream.side_effect = respond
        lease = self.run_message(fixtures.message(user="102", mid="quote-edit", parts=[
            fixtures.quoted(reply_id), fixtures.text("#ds 把这张图改成绿色"),
        ]))
        self.assertEqual(self.upstream_calls[-1]["inputs"], [self.output])
        self.assertNotIn("private-history-sentinel", repr(self.calls))
        imported = re.findall(r"编辑引用 ([0-9a-f]{32})", repr(self.calls[0]["input"]))[0]
        self.assertNotEqual(imported, operation["image_ids"][0])
        self.assertIsNone(self.images.repository.get(imported, "101"))
        self.assertIsNotNone(self.images.repository.get(imported, "102"))
        record = self.storage.repositories.ai_run.get(lease.run_id)
        self.run_gpt(fixtures.message(user="102", mid="gpt-edit-again", parts=[
            fixtures.quoted(record["reply_ids"][0]), fixtures.text("#gpt 增加白色背景"),
        ]))
        self.assertEqual(self.upstream_calls[-1]["inputs"], [self.output])
        self.reply.get_msg.assert_not_called()
        self.assertIsNone(prepare_talk(
            fixtures.message(parts=[fixtures.quoted(reply_id)]), lambda: TalkSettings(reply_enabled=True),
            self.storage.repositories.ai_run.find_reply,
        ))

    def test_shared_user_lock_global_capacity_quota_and_resend_across_entries(self):
        save_settings(self.storage, {"image_generation_enabled": True, "image_input_providers": ["ds"], "max_active_image_generations": 1})
        entered, release = self.gate()

        def slow(**kwargs):
            entered.set()
            release.wait(5)
            return self.generated(**kwargs)

        self.upstream.side_effect = slow
        self.responses(fixtures.completion(None, [call("generate_image", image_arguments())]), fixtures.completion("已生成。"))
        lease = self.start(fixtures.message("#ds 画一只蓝色小鸟", mid="busy-ai"))
        self.assertTrue(entered.wait(5))
        self.run_gpt(fixtures.message("#gpt 画太阳", mid="busy-gpt"))
        self.run_gpt(fixtures.message("#gpt 画太阳", user="102", mid="capacity"))
        self.assertEqual(self.upstream.call_count, 1)
        self.assertIn("上一张图片", repr(self.reply.sent))
        self.assertIn("请求较多", repr(self.reply.sent))
        release.set()
        self.assertTrue(lease.finished.wait(5))
        self.image_config.return_value = ("https://images.invalid/v1", "unit-test-only", "gpt-image-2.5", 1)
        self.run_gpt(fixtures.message("#gpt 画太阳", mid="quota"))
        self.assertIn("次数已达上限", repr(self.reply.sent))
        self.run_gpt(fixtures.message("#gpt 重发", group="20", mid="resend-other-location"))
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)
        self.assertEqual(self.reply.sent[-1][1], "20")
        self.assertEqual(self.storage.repositories.ai_run.get(lease.run_id)["source"]["location_id"], "10")

    def test_full_background_executor_rejects_generation_and_resends(self):
        self.run_gpt(fixtures.message("#gpt 画太阳", mid="saved-image"))
        saved = self.operations()
        with patch.object(self.background_executor, "submit", return_value=None) as submit:
            for index, (handle, command) in enumerate((
                (self.gpt.handle, "#gptgif 画太阳"),
                (self.gpt.handle, "#gpt 重发"),
                (self.start, "#luna 重发图片"),
            )):
                with self.subTest(command=command):
                    msg = fixtures.message(command, mid=f"executor-full-{index}")
                    self.assertIsNone(handle(msg))
                    self.assertIn("当前生图请求较多", repr(self.reply.sent[-1]))
                    row = self.storage._conn.execute(
                        "SELECT status, send_status, error_code FROM ai_runs WHERE source_key=?",
                        (MessageSource.from_message(msg).event_key,),
                    ).fetchone()
                    self.assertEqual(tuple(row), ("failed", "skipped", "image_capacity"))
            self.assertEqual(submit.call_count, 3)
        self.assertEqual(self.operations(), saved)
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)

    def test_gpt_reads_tui_counter_updates_without_recreating_controller(self):
        crud = TerminalTableCrudService(storage=self.storage, schema=TerminalTableSchemaGuard())
        row = {"namespace": "gpt_image", "subject_id": "101"}
        self.assertTrue(crud.insert_row("usage_counters", {**row, "count": "30"}))

        self.run_gpt(fixtures.message("#gpt 画太阳", mid="quota-before-update"))
        self.assertIn("次数已达上限", repr(self.reply.sent[-1]))
        self.upstream.assert_not_called()
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 30)

        self.assertTrue(crud.update_row("usage_counters", row, {**row, "count": "5"}))
        self.run_gpt(fixtures.message("#gpt 画太阳", mid="quota-after-decrease"))
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.operations()[0]["status"], "completed")
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 6)

        self.assertTrue(crud.update_row("usage_counters", row, {**row, "count": "30"}))
        self.run_gpt(fixtures.message("#gpt 画太阳", mid="quota-after-increase"))
        self.assertIn("次数已达上限", repr(self.reply.sent[-1]))
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 30)

    def test_unknown_generation_is_not_retried_by_ai_but_new_gpt_request_generates(self):
        self.upstream.side_effect = requests.Timeout("private-upstream-detail")
        self.responses(
            fixtures.completion(None, [call("generate_image", image_arguments())]), fixtures.completion("生成结果未知。"),
            fixtures.completion(None, [call("generate_image", image_arguments())]), fixtures.completion("生成结果未知。"),
        )
        self.run_message(fixtures.message("#ds 画一只蓝色小鸟", mid="unknown"))
        self.assertEqual(self.operations()[0]["status"], "unknown")
        self.assertEqual(self.storage.get_counter("gpt_image", "101", 0), 0)
        self.run_message(fixtures.message("#ds 画一只蓝色小鸟", mid="unknown-repeat"))
        self.assertEqual(self.upstream.call_count, 1)
        self.assertNotIn("private-upstream-detail", repr(self.reply.sent) + repr(self.calls))
        self.upstream.side_effect = self.generated
        self.run_gpt(fixtures.message("#gpt 画一只蓝色小鸟", mid="new-after-unknown"))
        self.assertEqual(self.upstream.call_count, 2)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)
        self.run_gpt(fixtures.message("#gpt 重新生成 画一只蓝色小鸟", mid="explicit-new"))
        self.assertEqual(self.upstream.call_count, 3)
        self.assertEqual(self.upstream_calls[-1]["prompt"], "画一只蓝色小鸟")
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 2)

    def test_failed_delivery_reuses_saved_result_without_credentials_or_extra_charge(self):
        with patch.object(self.gpt.sender, "send_images", side_effect=DeliveryError("failed", "rejected")):
            self.run_gpt(fixtures.message("#gpt 画一只蓝色小鸟", mid="failed-send"))
        self.assertEqual(self.operations()[0]["send_status"], "failed")
        self.image_config.side_effect = AssertionError("resend must not read provider credentials")
        resend = fixtures.message("#gpt 重发", mid="resend", group=None)
        self.run_gpt(resend)
        self.assertIsNone(self.run_gpt(resend))
        self.assertEqual(self.operations()[0]["send_status"], "sent")
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)
        saved_image = next(part for part in self.reply.sent[-1][2] if isinstance(part, tuple) and part[0] == "image")
        before = self.stream.call_count
        self.start(fixtures.message("#luna 重发图片", mid="ai-resend", group="20"))
        self.wait_for(lambda: self.reply.sent[-1][1] == "20" and saved_image in self.reply.sent[-1][2])
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)
        self.assertEqual(self.stream.call_count, before)
        self.assertEqual(state.snapshot("101")["cnt"], 0)

    def test_unknown_delivery_resend_keeps_receipt_and_new_request_generates(self):
        with patch.object(self.gpt.sender, "send_images", side_effect=RuntimeError("transport uncertain")):
            self.run_gpt(fixtures.message("#gpt 画一只蓝色小鸟", mid="unknown-delivery"))
        self.assertEqual(self.operations()[0]["send_status"], "unknown")
        with patch.object(self.gpt.sender, "send_images", wraps=self.gpt.sender.send_images) as send:
            self.run_gpt(fixtures.message("#gpt 重发", mid="explicit-resend"))
            send.assert_called_once()
            operation = self.operations()[0]
            source = MessageSource.from_message(fixtures.message()).record()
            indexed = self.storage.repositories.ai_run.find_reply(source, operation["delivery"]["message_ids"][0])
            self.assertEqual(indexed["checkpoint"]["result_images"], operation["image_ids"])
            self.assertEqual(self.upstream.call_count, 1)
            self.run_gpt(fixtures.message("#gpt 画一只蓝色小鸟", mid="normal-repeat"))
            self.assertEqual(send.call_count, 2)
        self.assertEqual(len(self.operations()), 2)
        self.assertEqual(self.upstream.call_count, 2)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 2)

    def test_cancelled_generation_saves_late_result_without_restoring_cleared_history(self):
        entered, release = self.gate()

        def slow(**kwargs):
            entered.set()
            release.wait(5)
            return self.generated(**kwargs)

        self.upstream.side_effect = slow
        self.responses(fixtures.completion(None, [call("generate_image", image_arguments())]))
        old = self.start(fixtures.message("#ds 画一只蓝色小鸟", mid="cancelled-image"))
        self.assertTrue(entered.wait(5))
        self.start(fixtures.message("#ds 清空对话记录", mid="clear-image"))
        self.assertTrue(old.finished.wait(5))
        self.responses(fixtures.completion("new-answer"))
        self.run_message(fixtures.message("#ds new-question", mid="new-question"))
        release.set()
        self.wait_for(lambda: self.operations()[0]["status"] == "completed")
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)
        self.assertEqual(self.operations()[0]["send_status"], "pending")
        history = state.snapshot("101")
        self.assertNotIn("蓝色小鸟", repr(history))
        self.assertIn("new-answer", repr(history))
        self.assertEqual(history["cnt"], 1)
        self.assertEqual(self.storage.repositories.ai_run.get(old.run_id)["status"], "cancelled")
        self.assertFalse(any(part[0] == "image" for sent in self.reply.sent for part in sent[2] if isinstance(part, tuple)))

    def test_image_tool_timeout_does_not_retry_and_retains_late_output(self):
        entered, release = self.gate()

        def slow(**kwargs):
            entered.set()
            release.wait(5)
            return self.generated(**kwargs)

        self.upstream.side_effect = slow
        specs = tuple(replace(spec, timeout_seconds=0.3) if spec.name == "generate_image" else spec for spec in TOOL_SPECS)
        self.responses(fixtures.completion(None, [call("generate_image", image_arguments())]), fixtures.completion("生成暂未确认。"))
        with patch.object(executor, "ToolRegistry", return_value=ToolRegistry(specs)):
            lease = self.run_message(fixtures.message("#ds 画一只蓝色小鸟", mid="tool-timeout"))
        self.assertTrue(entered.is_set())
        result = self.storage.repositories.ai_run.get(lease.run_id)["checkpoint"]["calls"][0]["result"]
        self.assertEqual(result["error_code"], "generation_unknown")
        self.assertFalse(result["retryable"])
        release.set()
        self.wait_for(lambda: self.operations()[0]["status"] == "completed")
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.operations()[0]["send_status"], "pending")

    def test_cache_cleanup_protects_failed_delivery_and_all_active_references(self):
        with patch.object(self.gpt.sender, "send_images", side_effect=DeliveryError("failed", "rejected")):
            self.run_gpt(fixtures.message("#gpt 画一只蓝色小鸟", mid="protected-image"))
        operation = self.operations()[0]
        image_id = operation["image_ids"][0]
        first, _ = self.image_run(mid="first-reference")
        second, _ = self.image_run(mid="second-reference")
        self.images.repository.protect(image_id, "101", first)
        self.images.repository.protect(image_id, "101", second)
        self.storage.repositories.ai_run.update(second, status="completed", send_status="sent")
        with self.storage._conn:
            self.storage._conn.execute("UPDATE ai_images SET expires_at=1")
            self.storage._conn.execute("UPDATE ai_image_operations SET send_status='sent'")
        self.images.cleanup(TalkSettings(), force=True)
        self.assertEqual(self.images.repository.get(image_id, "101")["status"], "ready")
        self.storage.repositories.ai_run.update(first, status="completed", send_status="sent")
        with self.storage._conn:
            self.storage._conn.execute("UPDATE ai_image_operations SET send_status='failed'")
        self.images.cleanup(TalkSettings(), force=True)
        self.assertEqual(self.images.repository.get(image_id, "101")["status"], "ready")
        _, content = self.images.load_bytes(image_id, "101", second, TalkSettings(), lambda: None)
        self.assertEqual(content, self.output)
        with self.storage._conn:
            self.storage._conn.execute("UPDATE ai_image_operations SET send_status='sent'")
        self.images.cleanup(TalkSettings(), force=True)
        self.assertIsNone(self.images.repository.get(image_id, "101"))
        self.assertEqual(self.upstream.call_count, 1)

    def test_atomic_image_settlement_recovery_and_schema_keep_existing_history(self):
        run_id, source = self.image_run(mid="atomic-image")
        repo = self.storage.repositories.image_operation
        record, _ = repo.reserve(user_id="101", request_key="atomic", signature="same", run_id=run_id,
                                 input_ids=[], worker_token="old-process", limit=30, capacity=2,
                                 retention_seconds=86400, regenerate=False)
        repo.start(record["operation_id"], "101")
        image_id = self.images.capture_bytes("101", self.output, source, run_id, TalkSettings(), lambda: None)
        with self.storage._conn:
            self.storage._conn.execute("CREATE TRIGGER fail_image_count BEFORE INSERT ON usage_counters BEGIN SELECT RAISE(ABORT, 'controlled failure'); END")
        with self.assertRaises(sqlite3.DatabaseError):
            repo.complete(record["operation_id"], "101", [image_id])
        self.assertEqual(repo.get(record["operation_id"], "101")["charged"], 0)
        with self.storage._conn:
            self.storage._conn.execute("DROP TRIGGER fail_image_count")
        repo.complete(record["operation_id"], "101", [image_id])
        repo.complete(record["operation_id"], "101", [image_id])
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)
        pending, _ = repo.reserve(user_id="102", request_key="unfinished", signature="unknown", run_id=run_id,
                                  input_ids=[], worker_token="old-process", limit=30, capacity=2,
                                  retention_seconds=86400, regenerate=False)
        repo.start(pending["operation_id"], "102")
        repo.recover("new-process")
        self.assertEqual(repo.get(pending["operation_id"], "102")["status"], "unknown")
        self.storage.init_schema()
        self.assertEqual(repo.get(record["operation_id"], "101")["image_ids"], [image_id])
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)
        self.upstream.assert_not_called()

    def test_confirmed_image_is_delivered_if_model_finalization_fails_or_vision_is_disabled(self):
        for enabled in (True, False):
            with self.subTest(vision=enabled):
                save_settings(self.storage, {"image_generation_enabled": True, "image_input_providers": ["ds"] if enabled else []})
                self.stream.side_effect = [
                    fixtures.completion(None, [call("generate_image", image_arguments())]),
                    RuntimeError("private-provider-failure"),
                ]
                lease = self.run_message(fixtures.message("#ds 画一只蓝色小鸟", user="101" if enabled else "102", mid=f"model-final-{enabled}"))
                record = self.storage.repositories.ai_run.get(lease.run_id)
                self.assertEqual((record["status"], record["send_status"]), ("completed", "sent"))
                self.assertEqual(len(record["checkpoint"]["result_images"]), 1)
                self.assertNotIn("private-provider-failure", repr(self.reply.sent))

    def test_late_image_receipt_does_not_overwrite_a_new_resend_or_duplicate_charge(self):
        entered, release = self.gate()
        real_send = self.controller.sender.send_images

        def slow_send(*args, **kwargs):
            entered.set()
            release.wait(5)
            return real_send(*args, **kwargs)

        self.responses(fixtures.completion(None, [call("generate_image", image_arguments())]), fixtures.completion("已生成。"))
        with patch.object(self.controller.sender, "send_images", side_effect=slow_send):
            lease = self.start(fixtures.message("#ds 画一只蓝色小鸟", mid="late-send"))
            self.assertTrue(entered.wait(5))
            state.cancel("101")
            self.assertTrue(lease.finished.wait(5))
            self.assertEqual(self.operations()[0]["send_status"], "unknown")
            self.run_gpt(fixtures.message("#gpt 重发", group="20", mid="new-resend"))
            latest_delivery = copy.deepcopy(self.operations()[0]["delivery"])
            release.set()
            self.wait_for(lambda: self.storage.repositories.ai_run.get(lease.run_id)["send_status"] == "sent")
            old_receipt = self.storage.repositories.ai_run.get(lease.run_id)["reply_ids"][0]
            self.wait_for(lambda: self.images.repository.get(self.operations()[0]["image_ids"][0], "101")["source"].get("message_id") == old_receipt)
        self.assertEqual(self.operations()[0]["delivery"], latest_delivery)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)
        self.assertEqual(self.upstream.call_count, 1)

    def test_cancel_before_image_send_keeps_skipped_status_and_prevents_late_send(self):
        entered, release = self.gate()
        original_resolve = self.images.resolve
        self.responses(fixtures.completion(None, [call("generate_image", image_arguments())]))
        save_settings(self.storage, {"image_generation_enabled": True})

        def delayed_resolve(*args, **kwargs):
            entered.set()
            release.wait(5)
            return original_resolve(*args, **kwargs)

        with patch.object(self.images, "resolve", side_effect=delayed_resolve):
            lease = self.start(fixtures.message("#ds 画一只蓝色小鸟", mid="stop-before-send"))
            self.assertTrue(entered.wait(5))
            state.cancel("101")
            self.assertTrue(lease.finished.wait(5))
            self.assertEqual(self.storage.repositories.ai_run.get(lease.run_id)["send_status"], "skipped")
            release.set()
        self.assertEqual(self.operations()[0]["send_status"], "pending")
        self.assertFalse(any(part[0] == "image" for sent in self.reply.sent for part in sent[2] if isinstance(part, tuple)))
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)

    def test_definite_provider_rejection_is_not_charged_or_automatically_retried(self):
        response = requests.Response()
        response.status_code = 400
        self.upstream.side_effect = requests.HTTPError("private-error-body", response=response)
        rejected = fixtures.message("#gpt 画一只蓝色小鸟", mid="rejected")
        self.run_gpt(rejected)
        self.assertIsNone(self.run_gpt(rejected))
        self.assertEqual(self.upstream.call_count, 1)
        self.assertEqual(self.operations()[0]["status"], "failed")
        self.assertEqual(self.storage.get_counter("gpt_image", "101", 0), 0)
        self.assertNotIn("private-error-body", repr(self.reply.sent))
        self.upstream.side_effect = self.generated
        self.run_gpt(fixtures.message("#gpt 画一只蓝色小鸟", mid="new-after-rejection"))
        self.assertEqual(self.upstream.call_count, 2)
        self.assertEqual(self.storage.get_counter("gpt_image", "101"), 1)

    def test_image_schema_disabled_capability_and_ownership_prevent_upstream_calls(self):
        registry = ToolRegistry()
        for arguments in (
            {**image_arguments(image_ids=["image"]), "user_id": "102"},
            image_arguments(image_ids=[]), image_arguments(image_ids="image"),
            image_arguments(image_ids=[123]), image_arguments(regenerate="false", image_ids=["image"]),
        ):
            with self.assertRaises(ToolFailure):
                registry.validate("edit_image", arguments, raw_length=len(json.dumps(arguments)))
        save_settings(self.storage, {"image_generation_enabled": False})
        self.responses(fixtures.completion(None, [call("generate_image", image_arguments())]), fixtures.completion("生图未启用。"))
        lease = self.run_message(fixtures.message("#ds 画一张图", mid="disabled"))
        self.assertEqual(self.storage.repositories.ai_run.get(lease.run_id)["checkpoint"]["calls"][0]["result"]["error_code"], "image_generation_disabled")
        self.assertTrue({"generate_image", "edit_image"}.isdisjoint(tool["name"] for tool in self.calls[0]["tools"]))
        self.assertNotIn("本轮已提供图片工具", self.calls[0]["input"][0]["content"])
        run_id, source = self.image_run(mid="private-source")
        image_id = self.images.capture_bytes("101", self.output, source, run_id, TalkSettings(), lambda: None)
        with self.assertRaises(GenerationError) as failure:
            self.gpt.generation.generate(prompt="edit", image_ids=(image_id,), user_id="102", run_id=run_id,
                request_key="forged", settings=TalkSettings(), cancel_event=threading.Event(), deadline=time.monotonic() + 5)
        self.assertEqual(failure.exception.code, "image_access_denied")
        self.upstream.assert_not_called()

    def test_provider_adapter_keeps_sdk_options_and_repeated_singular_multipart_fields(self):
        encoded = base64.b64encode(self.output).decode("ascii")
        paths = [self.root / "first.png", self.root / "second.png"]
        for path in paths:
            path.write_bytes(self.output)
        client = Mock()
        client.images.generate.return_value = SimpleNamespace(data=[{"b64_json": encoded}])
        client.images.edit.return_value = SimpleNamespace(data=[{"b64_json": encoded}])
        factory = Mock()
        factory.return_value.__enter__ = Mock(return_value=client)
        factory.return_value.__exit__ = Mock(return_value=False)
        with patch.object(image_generator, "OpenAI", factory):
            for images in ([], paths[:1]):
                image_generator.generate_images(prompt="prompt", base_url="https://images.invalid/v1", api_key="unit-test-only",
                    model="gpt-image-2.5", input_images=images, timeout_seconds=7)
        self.assertEqual(factory.call_args.kwargs["max_retries"], 0)
        self.assertEqual(factory.call_args.kwargs["timeout"], 7)
        self.assertEqual(client.images.generate.call_args.kwargs["model"], "gpt-image-2.5")
        self.assertEqual(client.images.edit.call_count, 1)
        self.assertEqual(client.images.generate.call_args.kwargs["quality"], "high")
        self.assertEqual(client.images.edit.call_args.kwargs["quality"], "high")
        response = Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.json.return_value = {"data": [{"b64_json": encoded}]}
        uploads = []

        def post(url, **kwargs):
            uploads.extend((key, item[1].read()) for key, item in kwargs["files"])
            self.assertEqual(url, "https://images.invalid/v1/images/edits")
            self.assertEqual(kwargs["timeout"], 7)
            self.assertEqual(kwargs["data"]["n"], "1")
            self.assertEqual(kwargs["data"]["quality"], "high")
            return response

        with patch.object(image_generator.requests, "post", side_effect=post) as transport:
            image_generator.generate_images(prompt="prompt", base_url="https://images.invalid/v1", api_key="unit-test-only",
                model="gpt-image-2.5", input_images=paths, timeout_seconds=7)
            transport.assert_called_once()
        self.assertEqual(uploads, [("image", self.output), ("image", self.output)])


if __name__ == "__main__":
    unittest.main()
