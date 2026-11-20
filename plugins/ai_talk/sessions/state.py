from __future__ import annotations

import copy
import hashlib
import json
import threading
from dataclasses import dataclass, field
from typing import Any

from plugins.ai_talk.services.context import current_system_message, migrate_system_messages
from plugins.ai_talk.services.tool_registry import ToolResult


# 插件注册时绑定存储；导入模块不会打开生产数据库或读取配置凭据。
storage: Any = None
ai_message: dict[str, dict[str, Any]] = {}
_slots_lock = threading.Lock()
_slots: dict[str, _UserSlot] = {}
_capacity_lock = threading.Lock()
_active_runs: set[str] = set()


@dataclass(slots=True)
class SessionLease:
    user_id: str
    run_id: str
    generation: int
    messages: list[dict[str, Any]]
    cancel_event: threading.Event = field(default_factory=threading.Event)
    progress_stop: threading.Event = field(default_factory=threading.Event)
    finished: threading.Event = field(default_factory=threading.Event)
    base_message_count: int = 0
    received: int = 0
    committed: bool = False

    def check_cancelled(self) -> None:
        if self.cancel_event.is_set():
            raise InterruptedError("本轮对话已停止")


@dataclass(slots=True)
class _UserSlot:
    lock: Any = field(default_factory=threading.RLock)
    generation: int = 0
    active: SessionLease | None = None


def _slot(user_id: str) -> _UserSlot:
    with _slots_lock:
        return _slots.setdefault(str(user_id), _UserSlot())


def reserve_capacity(lease: SessionLease, limit: int) -> bool:
    with _capacity_lock:
        if len(_active_runs) >= limit:
            return False
        _active_runs.add(lease.run_id)
        return True


def release_capacity(lease: SessionLease) -> None:
    with _capacity_lock:
        _active_runs.discard(lease.run_id)


def history_digest(messages: list[dict[str, Any]]) -> str:
    payload = json.dumps(messages, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def repair_tool_history(
    messages: list[dict[str, Any]], code: str = "process_interrupted",
    results: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """保留可用内容，按调用 ID 补全错误结果；不执行或重放任何工具。"""
    repaired: list[dict[str, Any]] = []
    pending: dict[str, Any] = {}

    def flush() -> None:
        for call_id in pending:
            record = (results or {}).get(call_id) or ToolResult.failure(
                code, "该调用未取得确认结果，已停止；不要将其视为成功或自动重放。",
            ).record()
            repaired.append({"role": "tool", "tool_call_id": call_id, "content": json.dumps(record, ensure_ascii=False, separators=(",", ":"))})
        pending.clear()

    for original in messages:
        message = copy.deepcopy(original)
        if message.get("role") == "tool":
            call_id = message.get("tool_call_id")
            if call_id in pending:
                repaired.append(message)
                pending.pop(call_id)
            continue
        flush()
        if message.get("tool_calls"):
            valid = []
            for call in message["tool_calls"]:
                if not isinstance(call, dict):
                    continue
                call_id = call.get("id") or call.get("call_id")
                if isinstance(call_id, str) and call_id.strip() and call_id not in pending and isinstance(call.get("function"), dict):
                    call["id"] = call_id
                    valid.append(call)
                    pending[call_id] = call
            if valid:
                message["tool_calls"] = valid
            else:
                message.pop("tool_calls", None)
        repaired.append(message)
    flush()
    return repaired


def close_checkpoint(checkpoint: dict[str, Any], code: str, stage: str) -> dict[str, Any]:
    closed = copy.deepcopy(checkpoint)
    results = {}
    for call in closed.get("calls", []):
        if not call.get("result"):
            unknown = call.get("status") == "running"
            call["status"] = "unknown" if unknown else "skipped"
            call["result"] = ToolResult.failure(
                "result_unknown" if unknown else code,
                "调用已发起但结果未确认，不会自动重放。" if unknown else "调用尚未执行，本轮已停止。",
            ).record()
        results[call["id"]] = call["result"]
    closed["messages"] = repair_tool_history(closed.get("messages", []), code, results)
    closed.update(stage=stage, stop_reason=code)
    if closed.get("result_status") not in {"completed", "partial"}:
        closed["result_status"] = "failed"
    return closed


def default_user_state() -> dict[str, Any]:
    return {
        "messages": [current_system_message()],
        "send": 0, "get": 0,
    }


def save_user_state(user_id: str, *, count_delta: int | None = 0) -> None:
    storage.save_ai_session(str(user_id), ai_message[str(user_id)], count_delta=count_delta)


def init_user_state_if_needed(user_id: str) -> None:
    user_id = str(user_id)
    with _slot(user_id).lock:
        if user_id not in ai_message:
            ai_message[user_id] = default_user_state()
            save_user_state(user_id)


def get_count(user_id: str) -> int:
    return storage.repositories.ai_session.get_count(str(user_id))


def snapshot(user_id: str, *, include_count: bool = True) -> dict[str, Any]:
    user_id = str(user_id)
    with _slot(user_id).lock:
        result = copy.deepcopy(ai_message.get(user_id, default_user_state()))
        if include_count:
            result["cnt"] = get_count(user_id)
        return result


def begin(user_id: str, run_id: str, *, limit: int, exempt: bool = False) -> tuple[SessionLease | None, str]:
    user_id = str(user_id)
    slot = _slot(user_id)
    with slot.lock:
        if slot.active is not None:
            return None, "busy"
        if not exempt and get_count(user_id) >= limit:
            return None, "quota"
        user_state = ai_message.setdefault(user_id, default_user_state())
        lease = SessionLease(
            user_id, run_id, slot.generation, copy.deepcopy(user_state["messages"]),
            base_message_count=len(user_state["messages"]), received=user_state["get"] + 1,
        )
        previous_get = user_state["get"]
        user_state["get"] += 1
        try:
            save_user_state(user_id)
        except Exception:
            user_state["get"] = previous_get
            raise
        slot.active = lease
        return lease, ""


def is_current(lease: SessionLease) -> bool:
    slot = _slot(lease.user_id)
    with slot.lock:
        return slot.active is lease and slot.generation == lease.generation and not lease.cancel_event.is_set()


def commit(lease: SessionLease, *, count: bool = True, run_changes: dict[str, Any] | None = None) -> bool:
    """仅当前一轮可提交完整历史；被清空/停止的工作副本永远不能写回。"""
    slot = _slot(lease.user_id)
    with slot.lock:
        if not is_current(lease):
            return False
        if lease.committed:
            return True
        previous = ai_message[lease.user_id]
        updated = {
            **previous, "messages": migrate_system_messages(lease.messages),
            "send": previous["get"],
        }
        count_delta = int(count)
        if run_changes is None:
            storage.save_ai_session(lease.user_id, updated, count_delta=count_delta)
        elif not storage.repositories.ai_session.settle_run(
            lease.user_id, updated, lease.run_id, count_delta=count_delta, **run_changes,
        ):
            return False
        ai_message[lease.user_id] = updated
        lease.committed = True
        return True


def update_run(lease: SessionLease, **changes: Any) -> bool:
    with _slot(lease.user_id).lock:
        if not is_current(lease):
            return False
        storage.repositories.ai_run.update(lease.run_id, **changes)
        return True


def finish(lease: SessionLease) -> None:
    slot = _slot(lease.user_id)
    lease.progress_stop.set()
    try:
        with slot.lock:
            if slot.active is lease and slot.generation == lease.generation:
                try:
                    user_state = ai_message[lease.user_id]
                    if user_state["send"] != user_state["get"]:
                        user_state["send"] = user_state["get"]
                        save_user_state(lease.user_id)
                finally:
                    slot.active = None
    finally:
        release_capacity(lease)
        lease.finished.set()


def cancel(user_id: str) -> bool:
    user_id = str(user_id)
    slot = _slot(user_id)
    with slot.lock:
        lease = slot.active
        if lease is None:
            return False
        lease.cancel_event.set()
        lease.progress_stop.set()
        slot.generation += 1
        slot.active = None
        user_state = ai_message[user_id]
        user_state["send"] = user_state["get"]
        try:
            save_user_state(user_id)
        finally:
            release_capacity(lease)
            # 已经生成并结算的结果仍然有效；发送中取消不能撤销已发出的请求。
            if not lease.committed:
                storage.repositories.ai_run.update(lease.run_id, status="cancelled", send_status="skipped")
            else:
                storage.repositories.ai_run.cancel_delivery(lease.run_id)
        return True


def clear(user_id: str, *, reset_count: bool = False) -> None:
    user_id = str(user_id)
    slot = _slot(user_id)
    with slot.lock:
        cancel(user_id)
        slot.generation += 1
        previous = ai_message.get(user_id, default_user_state())
        fresh = default_user_state()
        if not reset_count:
            fresh["send"] = fresh["get"] = max(previous["send"], previous["get"])
        ai_message[user_id] = fresh
        save_user_state(user_id, count_delta=None if reset_count else 0)


def reset_count(user_id: str) -> None:
    user_id = str(user_id)
    with _slot(user_id).lock:
        storage.repositories.ai_session.reset_count(user_id)


def recover_unfinished_messages() -> None:
    for run in storage.repositories.ai_run.unfinished():
        checkpoint = run["checkpoint"]
        if checkpoint.get("version") != 1:
            continue
        closed = close_checkpoint(checkpoint, "process_interrupted", "interrupted")
        user_state = ai_message.get(run["user_id"])
        if (
            user_state is not None and user_state["get"] != user_state["send"]
            and checkpoint.get("session_received") == user_state["get"]
            and checkpoint.get("base_digest") == history_digest(user_state["messages"])
        ):
            tail = closed["messages"]
            if tail:
                tail.append({"role": "assistant", "content": "上轮执行因进程中断而结束，未自动重放工具。", "_run_id": run["run_id"]})
            updated = {**user_state, "messages": [*user_state["messages"], *tail], "send": user_state["get"]}
            closed["session_settled"] = True
            if storage.repositories.ai_session.settle_run(
                run["user_id"], updated, run["run_id"], status="interrupted", result="",
                error_code="process_interrupted", checkpoint=closed, send_status="skipped",
            ):
                ai_message[run["user_id"]] = updated
        else:
            # 清空或更新后的会话不接受旧检查点，只保存原运行的中断事实。
            storage.repositories.ai_run.update(run["run_id"], checkpoint=closed)
    for user_id, user_state in ai_message.items():
        if user_state["send"] == user_state["get"]:
            continue
        messages = user_state["messages"]
        last_user = next(
            (index for index in range(len(messages) - 1, -1, -1) if messages[index].get("role") == "user"),
            None,
        )
        if last_user is not None and not any(
            item.get("role") == "assistant" and not item.get("tool_calls") and item.get("content")
            for item in messages[last_user + 1:]
        ):
            user_state["messages"] = repair_tool_history(messages)
            user_state["messages"].append({"role": "assistant", "content": "上轮执行未完成，已补齐中断结果；可继续提问。"})
        user_state["send"] = user_state["get"] = max(user_state["send"], user_state["get"])
        save_user_state(user_id)


def initialize_state(bound_storage: Any) -> None:
    global storage, ai_message
    if storage is bound_storage:
        return
    with _slots_lock:
        for slot in _slots.values():
            if slot.active:
                slot.active.cancel_event.set()
                slot.active.progress_stop.set()
                release_capacity(slot.active)
        _slots.clear()
        storage = bound_storage
        ai_message = storage.load_ai_sessions()
        for user_state in ai_message.values():
            user_state.pop("cnt", None)
    recover_unfinished_messages()
    storage.repositories.ai_run.recover()
