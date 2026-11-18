from __future__ import annotations

import copy
import json
import socket
import threading
import time
import unittest
from dataclasses import replace
from email.message import Message as Headers
from unittest.mock import Mock, patch

from plugins._shared.ai_media.sending import DeliveryError
from plugins.ai_talk.features.ai_talk import TalkController
from plugins.ai_talk.services import executor, tool_functions
from plugins.ai_talk.services.context import select_context
from plugins.ai_talk.services.tool_registry import TOOL_SPECS, ToolContext, ToolFailure, ToolRegistry, ToolResult
from plugins.ai_talk.services.usage import TokenUsage
from plugins.ai_talk.sessions import state
from plugins.ai_talk.settings.runtime import TalkSettings, save_settings
from robot_core.persistence.storage import SQLiteStorage
from tests import test_ai_talk_foundation as fixtures


WAIT_NOTICE = "还在处理，完成后会回复"


def call(name="now_time", arguments=None, call_id="call-1"):
    return {"id": call_id, "type": "function", "function": {
        "name": name, "arguments": json.dumps(arguments or {}, ensure_ascii=False),
    }}


class ExecutorTests(unittest.TestCase):
    setUp = fixtures.AiTalkFoundationTests.setUp
    tearDown = fixtures.AiTalkFoundationTests.tearDown
    record_completion = fixtures.AiTalkFoundationTests.record_completion
    start = fixtures.AiTalkFoundationTests.start
    run_message = fixtures.AiTalkFoundationTests.run_message
    gate = fixtures.AiTalkFoundationTests.gate

    def responses(self, *values):
        pending = list(values)

        def next_response(client, request, **kwargs):
            self.calls.append(copy.deepcopy(request))
            return pending.pop(0)

        self.stream.side_effect = next_response

    def run_record(self, lease):
        return self.storage.repositories.ai_run.get(lease.run_id)

    def test_invalid_arguments_unknown_tool_and_identity_are_isolated_and_correctable(self):
        self.responses(
            fixtures.completion(None, [call("web_search", {"query": 4}, "bad"), call("unknown", {}, "unknown"),
                                       call("now_time", {"user_id": "202"}, "identity"), call(call_id="valid")]),
            fixtures.completion(None, [call("web_search", {"query": "corrected"}, "fixed")]),
            fixtures.completion("final answer"),
        )
        with patch.object(tool_functions, "now_time", return_value=ToolResult(True, "time")) as now, patch.object(
            tool_functions, "web_search", return_value=ToolResult(True, "search result"),
        ) as search:
            lease = self.run_message(fixtures.message("#ds lookup"))
        now.assert_called_once()
        search.assert_called_once()
        context = search.call_args.args[0]
        self.assertEqual((context.user_id, context.source["location_id"]), ("101", "10"))
        self.assertEqual(search.call_args.kwargs, {"query": "corrected"})
        rows = self.run_record(lease)["checkpoint"]["calls"]
        self.assertEqual([row["result"]["error_code"] for row in rows[:3]], ["invalid_arguments", "unknown_tool", "invalid_arguments"])
        for row in rows:
            self.assertEqual(set(row["result"]), {"ok", "data", "error_code", "retryable", "sources", "images"})
        select_context(state.snapshot("101")["messages"], TalkSettings())
        self.assertEqual(state.snapshot("101")["cnt"], 1)

    def test_transient_retry_shares_budget_and_successful_duplicate_reuses_result(self):
        self.responses(
            fixtures.completion(None, [call("web_search", {"query": "query"})]),
            fixtures.completion(None, [call("web_search", {"query": " query "}, "same")]),
            fixtures.completion("done"),
        )
        with patch.object(tool_functions, "web_search", side_effect=[ConnectionError("private-exception-body"), ToolResult(True, "found")]) as search:
            lease = self.run_message(fixtures.message("#ds query"))
        self.assertEqual(search.call_count, 2)
        record = self.run_record(lease)
        first, duplicate = record["checkpoint"]["calls"]
        self.assertEqual(first["attempts"], 2)
        self.assertTrue(duplicate["reused"])
        self.assertEqual(record["checkpoint"]["budget"]["tool_attempts"], 2)
        self.assertNotIn("private-exception-body", repr(record) + repr(self.reply.sent))

    def test_repeated_failure_forces_final_answer_without_another_query(self):
        self.responses(
            fixtures.completion(None, [call("web_search", {"query": "failed"})]),
            fixtures.completion(None, [call("web_search", {"query": "failed"}, "again")]),
            fixtures.completion("搜索失败，暂无法核实。"),
        )
        with patch.object(tool_functions, "web_search", side_effect=ToolFailure("upstream_busy", "暂不可用", retryable=True)) as search:
            lease = self.run_message(fixtures.message("#ds query"))
        self.assertEqual(search.call_count, 2)
        self.assertEqual(self.calls[-1]["tool_choice"], "none")
        self.assertEqual(self.run_record(lease)["checkpoint"]["stop_reason"], "repeated_call")

    def test_independent_timeout_does_not_abort_the_other_tool_or_keep_user_busy(self):
        entered, release = self.gate()
        specs = tuple(replace(spec, timeout_seconds=0.05) if spec.name == "web_search" else spec for spec in TOOL_SPECS)
        save_settings(self.storage, {"max_tool_attempts": 1})
        self.responses(fixtures.completion(None, [call("web_search", {"query": "slow"}), call(call_id="clock")]), fixtures.completion("partial answer"))
        with patch.object(executor, "ToolRegistry", return_value=ToolRegistry(specs)), patch.object(
            tool_functions, "web_search", side_effect=lambda *args, **kwargs: (entered.set(), release.wait(5), ToolResult(True, "late"))[-1],
        ):
            started = time.monotonic()
            lease = self.run_message(fixtures.message("#ds query"))
        self.assertLess(time.monotonic() - started, 2)
        rows = self.run_record(lease)["checkpoint"]["calls"]
        self.assertEqual(rows[0]["result"]["error_code"], "tool_timeout")
        self.assertTrue(rows[1]["result"]["ok"])
        self.assertFalse(state.is_current(lease))
        release.set()

    def test_stop_closes_all_registered_pairs_and_new_request_runs_before_old_io_finishes(self):
        entered, release = self.gate()
        save_settings(self.storage, {"max_active_requests": 1})
        self.responses(fixtures.completion(None, [call("web_search", {"query": "slow"}), call(call_id="not-started")]), fixtures.completion("new-answer"))
        with (
            patch.object(executor.threading, "Timer") as wait_timer,
            patch.object(tool_functions, "web_search", side_effect=lambda *args, **kwargs: (entered.set(), release.wait(5), ToolResult(True, "stale"))[-1]),
            patch.object(tool_functions, "now_time") as now,
        ):
            old = self.start(fixtures.message("#ds old question", mid="old"))
            self.assertTrue(entered.wait(2))
            self.start(fixtures.message("#ds 停止", mid="stop"))
            wait_timer.call_args.args[1]()  # 模拟停止时已经唤醒的定时器。
            self.assertTrue(old.finished.wait(2))
            wait_timer.return_value.cancel.assert_called_once()
            self.assertEqual(len(self.reply.sent), 1)
            self.assertIn("已停止本人的本轮对话", repr(self.reply.sent[0]))
            fresh = self.run_message(fixtures.message("#ds fresh", mid="fresh"))
            now.assert_not_called()
            self.assertFalse(release.is_set())
        record = self.run_record(old)
        self.assertEqual(record["status"], "cancelled")
        self.assertEqual([row["status"] for row in record["checkpoint"]["calls"]], ["unknown", "skipped"])
        select_context(record["checkpoint"]["messages"], TalkSettings())
        self.assertNotIn("old question", repr(state.snapshot("101")))
        self.assertEqual(self.run_record(fresh)["result"], "new-answer")
        self.assertEqual(state.snapshot("101")["cnt"], 1)
        release.set()

    def test_global_capacity_is_shared_by_controller_instances(self):
        entered, release = self.gate()
        save_settings(self.storage, {"max_active_requests": 1})
        other = TalkController(self.context, image_store=self.images)
        self.stream.side_effect = lambda *args, **kwargs: (entered.set(), release.wait(5), fixtures.completion())[-1]
        first = self.start(fixtures.message("#ds hold", mid="hold"))
        self.assertTrue(entered.wait(2))
        overflow = fixtures.message("#ds overflow", user="202", mid="overflow")
        self.assertTrue(other.matches(overflow))
        self.assertIsNone(other.handle(overflow))
        self.assertEqual(state.snapshot("202")["cnt"], 0)
        release.set()
        self.assertTrue(first.finished.wait(2))

    def test_tool_and_model_budgets_reserve_a_final_call_and_do_not_execute_overflow(self):
        save_settings(self.storage, {"max_model_calls": 2, "max_tool_calls": 1})
        self.responses(fixtures.completion(None, [call(), call("web_search", {"query": "overflow"}, "overflow")]), fixtures.completion("known result; remaining query was not run"))
        with patch.object(tool_functions, "web_search") as search:
            lease = self.run_message(fixtures.message("#ds query"))
        search.assert_not_called()
        self.assertEqual(self.calls[-1]["tool_choice"], "none")
        record = self.run_record(lease)
        self.assertEqual(record["checkpoint"]["budget"]["tool_attempts"], 1)
        self.assertEqual(record["usage"]["model_calls"], 2)
        select_context(state.snapshot("101")["messages"], TalkSettings())

    def test_total_deadline_returns_confirmed_partial_results(self):
        entered, release = self.gate()
        late_saved = threading.Event()
        update = self.storage.repositories.ai_run.update

        def save(run_id, **changes):
            update(run_id, **changes)
            calls = changes.get("usage", {}).get("calls", [])
            if len(calls) == 2 and calls[-1].get("status") == "completed":
                late_saved.set()
        save_settings(self.storage, {"max_run_seconds": 1.0, "final_response_reserve_seconds": 0.2, "max_model_calls": 2})
        count = 0

        def model(*args, **kwargs):
            nonlocal count
            count += 1
            if count == 1:
                return fixtures.completion(None, [call()])
            entered.set()
            release.wait(5)
            return fixtures.completion("too late")

        self.stream.side_effect = model
        started = time.monotonic()
        with patch.object(self.storage.repositories.ai_run, "update", side_effect=save):
            lease = self.run_message(fixtures.message("#ds query"))
            self.assertLess(time.monotonic() - started, 2.5)
            record = self.run_record(lease)
            self.assertEqual((record["status"], record["checkpoint"]["result_status"]), ("completed", "partial"))
            self.assertIn("已确认", record["result"])
            self.assertNotIn("too late", repr(self.reply.sent))
            release.set()
            self.assertTrue(late_saved.wait(2))

    def test_long_results_are_bounded_and_continuations_cannot_cross_runs(self):
        save_settings(self.storage, {"max_tool_result_chars": 1024})
        continuation = {}

        def model(client, request, **kwargs):
            self.calls.append(copy.deepcopy(request))
            if len(self.calls) == 1:
                return fixtures.completion(None, [call("web_search", {"query": "long"})])
            if len(self.calls) == 2:
                result = json.loads(request["input"][-1]["output"])
                continuation.update(result["data"]["next_read"])
                return fixtures.completion(None, [call("read_webpage", continuation, "page-2")])
            return fixtures.completion("done")

        self.stream.side_effect = model
        with patch.object(tool_functions, "web_search", return_value=ToolResult(True, "Long content " * 1000, sources=({"url": "https://example.com", "title": "source"},))):
            first = self.run_message(fixtures.message("#ds read", mid="long"))
        for row in self.run_record(first)["checkpoint"]["calls"]:
            self.assertLessEqual(len(json.dumps(row["result"], ensure_ascii=False, separators=(",", ":"))), 1024)
        self.responses(fixtures.completion(None, [call("read_webpage", continuation)]), fixtures.completion("reference unavailable"))
        second = self.run_message(fixtures.message("#ds read", user="202", mid="other"))
        self.assertEqual(self.run_record(second)["checkpoint"]["calls"][0]["result"]["error_code"], "resource_unavailable")

    def test_tools_execute_with_large_history_and_retired_token_limits(self):
        self.storage.set_value("ai_talk_settings", "global", {
            "context_budget_tokens": 3000, "context_output_reserve_tokens": 512,
            "max_tool_result_chars": 2048,
        })
        historical = "历史" * 20000
        state.ai_message["101"] = {**state.default_user_state(), "messages": [
            {"role": "user", "content": historical}, {"role": "assistant", "content": "old answer"},
        ]}
        self.responses(fixtures.completion(None, [call("web_search", {"query": "query"})]), fixtures.completion("done"))
        with patch.object(tool_functions, "web_search", return_value=ToolResult(True, "查询结果" * 1000)) as search:
            lease = self.run_message(fixtures.message("#ds query"))
        search.assert_called_once()
        self.assertIn(historical, str(self.calls[0]["input"]))
        self.assertNotIn("max_output_tokens", self.calls[0])
        record = self.run_record(lease)
        self.assertEqual(record["status"], "completed")
        self.assertTrue(record["checkpoint"]["calls"][0]["result"]["ok"])
        self.assertNotIn("剩余上下文不足", repr(self.reply.sent))
        self.assertGreater(record["usage"]["calls"][0]["estimated_input_tokens"], 32000)

    def test_failed_round_preserves_paired_tool_results_without_charging(self):
        failed = replace(fixtures.completion("partial"), status="failed", error_code="controlled_failure")
        self.responses(fixtures.completion(None, [call("unknown")]), failed, failed, fixtures.completion("next answer"))
        lease = self.run_message(fixtures.message("#ds failed question", mid="failed"))
        self.assertEqual(state.snapshot("101")["cnt"], 0)
        self.assertEqual(self.run_record(lease)["status"], "failed")
        self.assertIn("unknown_tool", repr(state.snapshot("101")["messages"]))
        select_context(state.snapshot("101")["messages"], TalkSettings())
        self.run_message(fixtures.message("#ds next", mid="next"))
        self.assertEqual(state.snapshot("101")["cnt"], 1)

    def test_settlement_is_atomic_idempotent_and_rolls_back_on_storage_failure(self):
        source = fixtures.MessageSource.from_message(fixtures.message(mid="atomic"))
        self.storage.repositories.ai_run.create("atomic", source.event_key, "101", "ds", source.record(), 3600)
        lease, _ = state.begin("101", "atomic", limit=10)
        self.leases.append(lease)
        lease.messages.extend([{"role": "user", "content": "question"}, {"role": "assistant", "content": "answer"}])
        changes = {"status": "completed", "result": "answer", "error_code": "", "checkpoint": {"session_settled": True}}
        with patch.object(self.storage.repositories.ai_session, "_write", side_effect=OSError("disk")):
            with self.assertRaises(OSError):
                state.commit(lease, run_changes=changes)
        self.assertEqual(self.run_record(lease)["status"], "running")
        self.assertEqual(self.storage.load_ai_sessions()["101"]["cnt"], 0)
        self.assertTrue(state.commit(lease, run_changes=changes))
        self.assertTrue(state.commit(lease, run_changes=changes))
        self.assertEqual(self.storage.load_ai_sessions()["101"]["cnt"], 1)
        self.assertTrue(state.cancel("101"))
        self.assertEqual((self.run_record(lease)["status"], self.run_record(lease)["send_status"]), ("completed", "skipped"))
        self.assertEqual(self.storage.load_ai_sessions()["101"]["cnt"], 1)
        state.finish(lease)

    def test_late_model_usage_does_not_restore_cancelled_state_or_duplicate_usage(self):
        entered, release = self.gate()
        received = threading.Event()
        update = self.storage.repositories.ai_run.update

        def save(run_id, **changes):
            update(run_id, **changes)
            if changes.get("usage", {}).get("input_tokens") == 31:
                received.set()

        self.stream.side_effect = lambda *args, **kwargs: (entered.set(), release.wait(5), replace(fixtures.completion("late"), usage=TokenUsage(31, 3, 20)))[-1]
        with patch.object(self.storage.repositories.ai_run, "update", side_effect=save):
            lease = self.start(fixtures.message("#ds late request", mid="late"))
            self.assertTrue(entered.wait(2))
            self.start(fixtures.message("#ds 停止", mid="stop"))
            self.assertTrue(lease.finished.wait(2))
            before = state.snapshot("101")
            release.set()
            self.assertTrue(received.wait(2))
        record = self.run_record(lease)
        self.assertEqual(record["status"], "cancelled")
        self.assertEqual((record["usage"]["model_calls"], record["usage"]["input_tokens"]), (1, 31))
        self.assertEqual(record["usage"]["calls"][0]["local_status"], "cancelled")
        self.assertEqual(state.snapshot("101"), before)
        self.assertNotIn("late", repr(self.reply.sent))

    def test_late_delivery_receipt_replaces_unknown_without_resending(self):
        entered, release = self.gate()
        received = threading.Event()
        send = self.reply.send_group_msg
        record_delivery = self.storage.repositories.ai_run.record_delivery

        def blocked_send(*args, **kwargs):
            message_id = send(*args, **kwargs)
            entered.set()
            release.wait(5)
            return message_id

        def save(run_id, delivery, **kwargs):
            record_delivery(run_id, delivery, **kwargs)
            if delivery["status"] == "sent":
                received.set()

        self.reply.send_group_msg = Mock(side_effect=blocked_send)
        with patch.object(self.storage.repositories.ai_run, "record_delivery", side_effect=save):
            lease = self.start(fixtures.message("#ds answer", mid="late-receipt"))
            self.assertTrue(entered.wait(2))
            self.start(fixtures.message("#ds 停止", group=None, mid="stop"))
            self.assertTrue(lease.finished.wait(2))
            self.assertEqual(self.run_record(lease)["send_status"], "unknown")
            release.set()
            self.assertTrue(received.wait(2))
        self.assertFalse(self.storage.repositories.ai_run.mark_delivery_unknown(lease.run_id))
        self.storage.repositories.ai_run.cancel_delivery(lease.run_id)
        record = self.run_record(lease)
        self.assertEqual(record["send_status"], "sent")
        self.assertEqual(record["reply_ids"], [self.reply.sent[0][3]])
        self.assertEqual(self.reply.send_group_msg.call_count, 1)
        self.assertEqual(state.snapshot("101")["cnt"], 1)

    def test_napcat_send_uses_one_attempt_for_missing_receipt_and_explicit_rejection(self):
        from robot_core.foundation.exceptions import CaptExceptions, ErrorType

        class Transport(fixtures.NapCatMessageSenderMixin):
            pass

        transport = Transport()
        transport.message_send_planner = fixtures.MessageSendPlanner(fixtures.MessageBuilder(self_id="900"))
        transport.send_group_msg = Mock(side_effect=AssertionError("retrying API must not be used"))
        transport.send_private_msg = Mock(side_effect=AssertionError("retrying API must not be used"))
        sender = fixtures.MessageSender(transport)
        for group in ("10", None):
            transport.request = Mock(return_value={"data": {}})
            with self.assertRaises(DeliveryError) as caught:
                sender.send_answer(fixtures.ReplyTarget.from_message(fixtures.message(group=group)), "answer", timeout=3)
            self.assertEqual(caught.exception.status, "unknown")
            transport.request.assert_called_once()
            self.assertEqual(transport.request.call_args.kwargs["timeout"], 3)
        transport.request = Mock(side_effect=CaptExceptions.out_ep(ErrorType.Connect_Error, "rejected"))
        with self.assertRaises(DeliveryError) as caught:
            sender.send_answer(fixtures.ReplyTarget.from_message(fixtures.message()), "answer")
        self.assertEqual(caught.exception.status, "failed")
        transport.request.assert_called_once()

    def test_delivery_failure_and_unknown_are_saved_separately_without_regeneration(self):
        for index, error in enumerate((DeliveryError("failed", "rejected"), TimeoutError("unknown transport"))):
            with self.subTest(status=getattr(error, "status", "unknown")):
                self.reply.send_group_msg = Mock(side_effect=error)
                incoming = fixtures.message("#ds answer", user=str(300 + index), mid=str(index))
                lease = self.run_message(incoming)
                record = self.run_record(lease)
                self.assertEqual(record["status"], "completed")
                self.assertEqual(record["send_status"], getattr(error, "status", "unknown"))
                self.assertEqual(record["delivery"]["attempts"], 1)
                before = self.stream.call_count
                self.assertIsNone(self.start(incoming))
                self.assertEqual(self.stream.call_count, before)
                self.assertEqual(state.snapshot(str(300 + index))["cnt"], 1)

    def test_fast_tool_round_only_sends_final_reply(self):
        self.responses(fixtures.completion(None, [call("web_search", {"query": "one"})]), fixtures.completion(None, [call("web_search", {"query": "two"}, "two")]), fixtures.completion("final"))
        runs = self.storage.repositories.ai_run
        with (
            patch.object(tool_functions, "web_search", return_value=ToolResult(True, "result")),
            patch.object(runs, "record_delivery", wraps=runs.record_delivery) as record_delivery,
        ):
            lease = self.run_message(fixtures.message("#ds search"))
        record = self.run_record(lease)
        self.assertEqual(len(self.reply.sent), 1)
        self.assertIn("final", repr(self.reply.sent[0][2]))
        self.assertEqual(record["reply_ids"], [self.reply.sent[0][3]])
        record_delivery.assert_called_once()
        run_id, receipt = record_delivery.call_args.args
        self.assertEqual(run_id, lease.run_id)
        self.assertEqual((receipt["status"], receipt["message_ids"]), ("sent", record["reply_ids"]))

    def test_consecutive_tools_share_one_wait_notice_and_only_final_reply_is_indexed(self):
        self.responses(
            *(fixtures.completion(None, [call("web_search", {"query": value}, value)])
              for value in ("private-query-marker", "two", "three")),
            fixtures.completion("final answer"),
        )

        def search(*args, **kwargs):
            time.sleep(0.08)
            return ToolResult(True, {"results": [{"title": "one"}, {"title": "two"}]})

        with (
            patch.object(executor, "WAIT_NOTICE_SECONDS", 0.15),
            patch.object(tool_functions, "web_search", side_effect=search),
        ):
            lease = self.run_message(fixtures.message("#ds search"))
        self.assertEqual(len(self.reply.sent), 2)
        notice, final = self.reply.sent
        self.assertIn(("text", WAIT_NOTICE), notice[2])
        self.assertIn("final answer", repr(final[2]))
        self.assertNotIn("private-query-marker", repr(self.reply.sent))
        record = self.run_record(lease)
        runs = self.storage.repositories.ai_run
        self.assertIsNone(runs.find_reply(record["source"], notice[3]))
        self.assertEqual(runs.find_reply(record["source"], final[3])["run_id"], lease.run_id)

    def test_search_timeout_retry_reports_reason_and_attempt_timings(self):
        specs = tuple(replace(spec, timeout_seconds=0.08) if spec.name == "web_search" else spec for spec in TOOL_SPECS)
        attempts = 0

        def search(*args, **kwargs):
            nonlocal attempts
            attempts += 1
            if attempts == 1:
                time.sleep(0.15)
            return ToolResult(True, {"results": []})

        self.responses(fixtures.completion(None, [call("web_search", {"query": "search"})]), fixtures.completion("final"))
        with (
            self.assertLogs(executor.logger.logger, level="INFO") as logs,
            patch.object(executor, "ToolRegistry", return_value=ToolRegistry(specs)),
            patch.object(tool_functions, "web_search", side_effect=search),
        ):
            lease = self.run_message(fixtures.message("#ds search"))
        self.assertEqual(len(self.reply.sent), 1)
        self.assertRegex("\n".join(logs.output), r"AI 工具准备重试 .*code=tool_timeout next_attempt=2")
        operation = self.run_record(lease)["checkpoint"]["calls"][0]
        self.assertEqual(operation["attempts"], 2)
        self.assertEqual(operation["attempt_results"][0]["error_code"], "tool_timeout")
        self.assertGreaterEqual(operation["attempt_results"][0]["elapsed_seconds"], 0.07)
        self.assertTrue(operation["attempt_results"][1]["ok"])

    def test_wait_notice_delivery_does_not_block_final_reply(self):
        wait_entered, release_wait = self.gate()
        search_entered, release_search = self.gate()
        wait_sent = threading.Event()
        original_send = self.reply.send_group_msg

        def send(group_id, messages):
            if ("text", WAIT_NOTICE) in messages:
                wait_entered.set()
                release_wait.wait(5)
                result = original_send(group_id, messages)
                wait_sent.set()
                return result
            return original_send(group_id, messages)

        def search(*args, **kwargs):
            search_entered.set()
            release_search.wait(5)
            return ToolResult(True, {"results": []})

        self.responses(fixtures.completion(None, [call("web_search", {"query": "search"})]), fixtures.completion("final"))
        with (
            patch.object(executor, "WAIT_NOTICE_SECONDS", 0.05),
            patch.object(self.reply, "send_group_msg", side_effect=send),
            patch.object(tool_functions, "web_search", side_effect=search),
        ):
            lease = self.start(fixtures.message("#ds search"))
            self.assertTrue(search_entered.wait(2))
            self.assertTrue(wait_entered.wait(2))
            release_search.set()
            self.assertTrue(lease.finished.wait(1), "final reply must not wait for the notice send")
            self.assertEqual(len(self.reply.sent), 1)
            self.assertIn("final", repr(self.reply.sent[0][2]))
            release_wait.set()
            self.assertTrue(wait_sent.wait(2))

    def test_restart_recovers_checkpoint_without_replay_and_preserves_unknown_delivery(self):
        source = fixtures.MessageSource.from_message(fixtures.message(mid="crashed"))
        self.storage.repositories.ai_run.create("crashed", source.event_key, "101", "ds", source.record(), 3600)
        lease, _ = state.begin("101", "crashed", limit=10)
        calls = [call(call_id="known"), call(call_id="uncertain"), call(call_id="pending")]
        checkpoint = {
            "version": 1, "session_received": lease.received, "base_digest": state.history_digest(lease.messages),
            "messages": [{"role": "user", "content": "question before crash"}, {"role": "assistant", "tool_calls": calls}],
            "calls": [{"id": "known", "status": "completed", "result": ToolResult(True, "confirmed result").record()},
                      {"id": "uncertain", "status": "running"}, {"id": "pending", "status": "pending"}],
        }
        self.storage.repositories.ai_run.update("crashed", status="waiting_tool", checkpoint=checkpoint)
        other_source = fixtures.MessageSource.from_message(fixtures.message(user="202", mid="sending"))
        self.storage.repositories.ai_run.create("sending", other_source.event_key, "202", "ds", other_source.record(), 3600)
        self.storage.repositories.ai_run.update("sending", status="completed", result="already generated", send_status="sending", delivery={"attempts": 1})
        reopened = SQLiteStorage(self.storage.database_path)
        try:
            with patch.object(tool_functions, "now_time") as tool:
                state.initialize_state(reopened)
                tool.assert_not_called()
            recovered = reopened.repositories.ai_run.get("crashed")
            self.assertEqual(recovered["status"], "interrupted")
            self.assertEqual([row["status"] for row in recovered["checkpoint"]["calls"]], ["completed", "unknown", "skipped"])
            self.assertIn("confirmed result", repr(state.snapshot("101")))
            self.assertEqual(state.snapshot("101")["cnt"], 0)
            select_context(state.snapshot("101")["messages"], TalkSettings())
            self.assertFalse(reopened.repositories.ai_run.create("replay", source.event_key, "101", "ds", source.record(), 3600))
            sent = reopened.repositories.ai_run.get("sending")
            self.assertEqual((sent["status"], sent["send_status"], sent["result"]), ("completed", "unknown", "already generated"))
            reopened.repositories.ai_run.recover()
            self.assertEqual(state.snapshot("101")["cnt"], 0)
        finally:
            reopened.close()


class WebpageTests(unittest.TestCase):
    def context(self):
        return ToolContext("101", "run", {}, (), threading.Event(), time.monotonic() + 5, 1024)

    def test_html_body_is_read_with_public_pinned_address_and_redirects_are_rechecked(self):
        headers = Headers()
        headers["Content-Type"] = "text/html; charset=utf-8"
        response = Mock(status=200, headers=headers)
        response.getheader.side_effect = lambda name, default=None: default
        response.read.side_effect = ["<html><title>标题</title><script>hidden()</script><p>可读正文</p></html>".encode("utf-8"), b""]
        connection = Mock()
        connection.getresponse.return_value = response
        public = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 80))]
        with patch.object(tool_functions.socket, "getaddrinfo", return_value=public), patch.object(tool_functions.socket, "create_connection") as connect, patch.object(tool_functions.http.client, "HTTPConnection", return_value=connection):
            result = tool_functions.read_webpage(self.context(), "http://example.com/page", 0)
        self.assertTrue(result.ok)
        self.assertIn("可读正文", result.data)
        self.assertNotIn("hidden", result.data)
        self.assertEqual(result.sources[0]["title"], "标题")
        self.assertEqual(connect.call_args.args[0], ("93.184.216.34", 80))
        response.status = 302
        response.getheader.side_effect = lambda name, default=None: "http://127.0.0.1/private" if name == "Location" else default
        private = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]
        with patch.object(tool_functions.socket, "getaddrinfo", side_effect=[public, private]), patch.object(tool_functions.socket, "create_connection") as connect, patch.object(tool_functions.http.client, "HTTPConnection", return_value=connection):
            with self.assertRaises(ToolFailure) as caught:
                tool_functions.read_webpage(self.context(), "http://example.com", 0)
        self.assertEqual(caught.exception.result.error_code, "invalid_url")
        self.assertEqual(connect.call_count, 1)

    def test_webpage_rejects_files_credentials_private_addresses_and_oversize_body(self):
        for url in ("file:///private", "http://user:secret@example.com", "http://example.com:8080", "http://127.0.0.1", "http://224.0.0.1"):
            with self.subTest(url=url), self.assertRaises(ToolFailure):
                tool_functions._public_address(url)
        headers = Headers()
        headers["Content-Type"] = "text/plain"
        response = Mock(status=200, headers=headers)
        response.getheader.side_effect = lambda name, default=None: default
        response.read.return_value = b"x" * (1024 * 1024 + 1)
        connection = Mock()
        connection.getresponse.return_value = response
        with patch.object(tool_functions, "_public_address", return_value=(tool_functions.urlsplit("http://example.com"), "93.184.216.34", 80)), patch.object(tool_functions.socket, "create_connection"), patch.object(tool_functions.http.client, "HTTPConnection", return_value=connection):
            with self.assertRaises(ToolFailure) as caught:
                tool_functions.read_webpage(self.context(), "http://example.com", 0)
        self.assertEqual(caught.exception.result.error_code, "page_too_large")


if __name__ == "__main__":
    unittest.main()
