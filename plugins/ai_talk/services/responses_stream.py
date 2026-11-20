from __future__ import annotations

import json
import re
import threading
import time
from contextlib import closing
from dataclasses import dataclass, field
from typing import Any

from plugins.ai_talk.services.usage import TokenUsage, value_of


@dataclass(frozen=True, slots=True)
class StreamCompletion:
    message: dict[str, Any]
    finish_reason: str | None
    first_content_seconds: float | None
    total_seconds: float
    chunk_count: int
    status: str = "completed"
    usage: TokenUsage = field(default_factory=TokenUsage)
    error_code: str = ""
    tool_arguments: dict[str, dict[str, Any]] = field(default_factory=dict)
    protocol_detail: str = ""

    def require_completed(self) -> None:
        if self.status != "completed" or self.error_code:
            raise CompletionError(self)


class CompletionError(RuntimeError):
    def __init__(self, completion: StreamCompletion) -> None:
        self.completion = completion
        super().__init__("模型未完整完成本次响应")


class CompletionCancelled(InterruptedError):
    def __init__(self, completion: StreamCompletion) -> None:
        self.completion = completion
        super().__init__("本轮对话已停止")


class _ProtocolError(ValueError):
    pass


@dataclass(slots=True)
class _Call:
    item_id: str = ""
    call_id: str = ""
    name: str = ""
    arguments: str = ""
    finalized: bool = False
    item_complete: bool = True

    def identify(self, name: str, value: Any) -> None:
        if value is None or value == "":
            return
        if not isinstance(value, str):
            raise _ProtocolError(f"工具调用字段 {name} 不是字符串")
        if getattr(self, name) and getattr(self, name) != value:
            raise _ProtocolError(f"工具调用字段 {name} 在事件间不一致")
        setattr(self, name, value)

    def update(self, item: Any, *, done: bool, final_snapshot: bool = False) -> None:
        call_id = value_of(item, "call_id")
        # 流中的 item.id 用于关联增量；最终快照只在 call_id 相同时允许换 item.id。
        same_call = final_snapshot and bool(self.call_id) and self.call_id == call_id
        self.identify("call_id", call_id)
        if not same_call:
            self.identify("item_id", value_of(item, "id"))
        self.identify("name", value_of(item, "name"))
        arguments = value_of(item, "arguments")
        if arguments is not None:
            if not isinstance(arguments, str):
                raise _ProtocolError("工具参数不是字符串")
            if done or arguments:
                self.arguments = arguments
        if done:
            # 截断的输出项仍可能随后带来 response.incomplete 和 usage。
            self.item_complete = value_of(item, "status") in {None, "completed"}
            self.finalized = isinstance(arguments, str) or self.finalized

    def result(self) -> tuple[dict[str, Any], dict[str, Any]]:
        if not self.finalized or not self.item_complete or not self.call_id.strip() or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", self.name):
            raise _ProtocolError("工具调用未完整接收")
        if len(self.arguments) > 262144:
            raise _ProtocolError("工具参数过长")
        try:
            parsed = json.loads(self.arguments, object_pairs_hook=_unique_object, parse_constant=_invalid_constant)
        except (ValueError, RecursionError):
            raise _ProtocolError("工具参数不是完整的 JSON 对象") from None
        if not isinstance(parsed, dict):
            raise _ProtocolError("工具参数不是对象")
        call = {"id": self.call_id, "type": "function", "function": {"name": self.name, "arguments": self.arguments}}
        return call, parsed


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("重复参数字段")
        result[key] = value
    return result


def _invalid_constant(value: str) -> None:
    raise ValueError("JSON 非有限值")


def _response_events(client: Any, request: dict[str, Any], cancel_event: threading.Event | None):
    def check() -> None:
        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError("本轮对话已停止")

    check()
    stream = client.responses.create(**request, stream=True)
    try:
        check()
        for event in stream:
            check()
            yield event
        check()
    finally:
        close = getattr(stream, "close", None)
        if callable(close):
            try:
                close()
            except Exception:
                pass


def stream_completion(
    client: Any,
    request: dict[str, Any],
    *,
    cancel_event: threading.Event | None = None,
) -> StreamCompletion:
    """终止事件确认成功后才暴露工具调用；异常结果仍携带已收到的真实用量。"""
    started = time.perf_counter()
    texts: dict[tuple[int, int, str], str] = {}
    calls: dict[int, _Call] = {}
    incomplete_messages: set[int] = set()
    first_content: float | None = None
    chunks = 0
    status, error_code = "interrupted", "missing_terminal_event"
    event_type = protocol_detail = ""
    usage = TokenUsage()
    cancelled = False

    def output_index(event: Any) -> int:
        index = value_of(event, "output_index", 0)
        if type(index) is not int or index < 0:
            raise _ProtocolError("输出项索引无效")
        return index

    def text_part(index: int, content_index: int, kind: str, text: Any, *, delta: bool) -> None:
        nonlocal first_content
        if not isinstance(text, str):
            raise _ProtocolError("文本输出无效")
        key = (index, content_index, kind)
        texts[key] = texts.get(key, "") + text if delta else text
        if text and first_content is None:
            first_content = time.perf_counter() - started

    def completed_item(index: int, item: Any, *, final_snapshot: bool = False) -> None:
        kind = value_of(item, "type")
        if kind == "function_call":
            calls.setdefault(index, _Call()).update(item, done=True, final_snapshot=final_snapshot)
        elif kind == "message":
            if value_of(item, "status") not in {None, "completed"}:
                incomplete_messages.add(index)
            else:
                incomplete_messages.discard(index)
            for key in list(texts):
                if key[0] == index:
                    del texts[key]
            for content_index, part in enumerate(value_of(item, "content", []) or []):
                part_type = value_of(part, "type")
                if part_type in {"output_text", "refusal"}:
                    text_part(index, content_index, part_type, value_of(part, "refusal" if part_type == "refusal" else "text", ""), delta=False)

    try:
        with closing(_response_events(client, request, cancel_event)) as events:
            for event in events:
                chunks += 1
                event_type = value_of(event, "type", "")
                response = value_of(event, "response")
                upstream_usage = value_of(response, "usage")
                if upstream_usage is not None:
                    usage = TokenUsage.from_upstream(upstream_usage)
                if event_type in {"response.output_text.delta", "response.output_text.done", "response.refusal.delta", "response.refusal.done"}:
                    delta = event_type.endswith(".delta")
                    refusal = ".refusal." in event_type
                    field_name = "delta" if delta else "refusal" if refusal else "text"
                    content_index = value_of(event, "content_index", 0)
                    if type(content_index) is not int or content_index < 0:
                        raise _ProtocolError("内容索引无效")
                    text_part(output_index(event), content_index, "refusal" if refusal else "output_text", value_of(event, field_name, ""), delta=delta)
                elif event_type == "response.output_item.added":
                    item = value_of(event, "item")
                    if value_of(item, "type") == "function_call":
                        calls.setdefault(output_index(event), _Call()).update(item, done=False)
                elif event_type in {"response.function_call_arguments.delta", "response.function_call_arguments.done"}:
                    call = calls.setdefault(output_index(event), _Call())
                    call.identify("item_id", value_of(event, "item_id"))
                    call.identify("name", value_of(event, "name"))
                    delta = event_type.endswith(".delta")
                    arguments = value_of(event, "delta" if delta else "arguments")
                    if not isinstance(arguments, str):
                        raise _ProtocolError("工具参数不是字符串")
                    if delta and call.finalized:
                        raise _ProtocolError("工具参数结束后又收到增量")
                    call.arguments = call.arguments + arguments if delta else arguments
                    call.finalized = not delta
                    if len(call.arguments) > 262144:
                        raise _ProtocolError("工具参数过长")
                elif event_type == "response.output_item.done":
                    completed_item(output_index(event), value_of(event, "item"))
                elif event_type == "response.completed":
                    status, error_code = "completed", ""
                    if response is None or value_of(response, "status") not in {None, "completed"} or value_of(response, "error"):
                        raise _ProtocolError("终止状态冲突")
                    output = value_of(response, "output")
                    if output:
                        if not isinstance(output, list):
                            raise _ProtocolError("最终输出结构无效")
                        final_calls = {index for index, item in enumerate(output) if value_of(item, "type") == "function_call"}
                        if calls.keys() - final_calls:
                            raise _ProtocolError("最终响应缺少工具输出项")
                        texts.clear()
                        incomplete_messages.clear()
                        for index, item in enumerate(output):
                            completed_item(index, item, final_snapshot=True)
                    if incomplete_messages:
                        raise _ProtocolError("消息输出项未完成")
                    break
                elif event_type in {"response.failed", "response.incomplete", "response.cancelled", "error"}:
                    status = {"response.incomplete": "incomplete", "response.cancelled": "cancelled"}.get(event_type, "failed")
                    reason = value_of(value_of(response, "incomplete_details"), "reason")
                    error_code = reason if reason in {"max_output_tokens", "content_filter"} else f"upstream_{status}"
                    break
    except InterruptedError:
        cancelled = True
        status, error_code = "cancelled", "cancelled"
    except _ProtocolError as exc:
        status, error_code = "failed", "invalid_response"
        protocol_detail = f"{event_type}: {exc}"
    except Exception as exc:
        status = "interrupted" if chunks else "failed"
        http_status = getattr(exc, "status_code", None)
        error_code = f"request_http_{http_status}" if type(http_status) is int and 400 <= http_status <= 599 else "transport_error"

    tool_results: list[dict[str, Any]] = []
    tool_arguments: dict[str, dict[str, Any]] = {}
    if status == "completed":
        try:
            for index in sorted(calls):
                call = calls[index]
                tool_result, arguments = call.result()
                if call.call_id in tool_arguments:
                    raise _ProtocolError("重复的工具调用 ID")
                tool_results.append(tool_result)
                tool_arguments[call.call_id] = arguments
        except _ProtocolError as exc:
            status, error_code = "failed", "invalid_tool_call"
            protocol_detail = f"工具调用汇总: {exc}"
            tool_results.clear()
            tool_arguments.clear()
    content = "".join(texts[key] for key in sorted(texts))
    if status == "completed" and not tool_results and not content.strip():
        status, error_code = "failed", "empty_response"
    message: dict[str, Any] = {"role": "assistant", "content": content or None}
    if tool_results:
        message["tool_calls"] = tool_results
    result = StreamCompletion(
        message, ("tool_calls" if tool_results else "stop") if status == "completed" else status,
        first_content, time.perf_counter() - started, chunks, status, usage, error_code,
        tool_arguments=tool_arguments, protocol_detail=protocol_detail,
    )
    if cancelled:
        raise CompletionCancelled(result)
    return result
