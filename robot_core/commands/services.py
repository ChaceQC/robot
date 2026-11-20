from __future__ import annotations

import threading
from datetime import datetime
from typing import Any, Iterable

from robot_core.observability import logger
from robot_core.observability.timing import format_duration
from robot_core.commands.models import CommandEntry
from robot_core.persistence.storage import SQLiteStorage
from robot_core.foundation.types import Type
from robot_napcat.message import Message
from robot_napcat.reply import Reply


log = logger.get_logger("command")


class MessageStatsRecorder:
    """群消息发言统计服务。

    事件线程只更新内存计数；后台线程按间隔把多个计数合并到一个 SQLite
    事务中，避免每条群消息都同步提交磁盘。
    """

    def __init__(self, storage: SQLiteStorage, *, flush_interval: float = 2.0) -> None:
        self.storage = storage
        self.flush_interval = max(0.05, float(flush_interval))
        self._pending: dict[tuple[str, str, str], tuple[str, int]] = {}
        self._pending_lock = threading.RLock()
        self._flush_lock = threading.Lock()
        self._stop_event = threading.Event()
        self._closed = False
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        with self._pending_lock:
            if self._closed or self._thread is not None:
                return
            self._thread = threading.Thread(
                target=self._worker,
                name="robot-message-stats",
                daemon=True,
            )
            self._thread.start()

    def record(self, msg: Message) -> None:
        if not (msg.is_message and msg.is_group and msg.group_id and msg.user_id and msg.time):
            return
        now_date = datetime.fromtimestamp(msg.time).strftime("%Y-%m-%d")
        key = (str(msg.group_id), now_date, str(msg.user_id))
        nickname = msg.sender_name or str(msg.user_id)
        with self._pending_lock:
            if self._closed:
                return
            previous = self._pending.get(key)
            self._pending[key] = (nickname, (previous[1] if previous else 0) + 1)

    def flush(self) -> None:
        with self._flush_lock:
            rows = self._take_pending()
            if not rows:
                return
            try:
                self.storage.increment_message_stats(rows)
            except Exception:
                self._restore_pending(rows)
                log.exception("批量写入消息统计失败 rows=%s", len(rows))

    def close(self) -> None:
        with self._pending_lock:
            if self._closed:
                return
            self._closed = True
            thread = self._thread
        self._stop_event.set()
        if thread is not None and thread is not threading.current_thread():
            thread.join(timeout=max(5.0, self.flush_interval + 1.0))
        self.flush()

    def _worker(self) -> None:
        while not self._stop_event.wait(self.flush_interval):
            self.flush()
        self.flush()

    def _take_pending(self) -> list[tuple[str, str, str, str, int]]:
        with self._pending_lock:
            if not self._pending:
                return []
            rows = [
                (group_id, date, user_id, nickname, count)
                for (group_id, date, user_id), (nickname, count) in self._pending.items()
            ]
            self._pending.clear()
            return rows

    def _restore_pending(self, rows: Iterable[tuple[str, str, str, str, int]]) -> None:
        with self._pending_lock:
            for group_id, date, user_id, nickname, count in rows:
                key = (group_id, date, user_id)
                current = self._pending.get(key)
                self._pending[key] = (nickname, count + (current[1] if current else 0))


class CommandExecutionService:
    """命令 handler 执行服务。"""

    def execute(self, entries: Iterable[CommandEntry], msg: Message) -> None:
        for entry in entries:
            started = datetime.now()
            handler_name = self._handler_name(entry)
            try:
                entry.handler(msg)
                cost = (datetime.now() - started).total_seconds()
                log.info(
                    "插件执行完成 plugin=%s handler=%s cost=%s",
                    entry.plugin,
                    handler_name,
                    format_duration(cost),
                )
            except Exception as exc:
                log.exception("插件执行失败 plugin=%s handler=%s error=%s", entry.plugin, handler_name, exc)

    @staticmethod
    def _handler_name(entry: CommandEntry) -> str:
        return str(getattr(entry.handler, "__name__", entry.handler.__class__.__name__))


class CommandReplyService:
    """命令内常用回复服务。"""

    def __init__(self, reply: Reply) -> None:
        self.reply = reply

    def reply_text(self, msg: Message, text: str, *, at: bool = False) -> None:
        if msg.is_group and msg.group_id:
            messages: list[tuple[str, Any]] = []
            if at and msg.user_id:
                messages.append((Type.Msg.at, msg.user_id))
                messages.append((Type.Msg.text, "\n"))
            messages.append((Type.Msg.text, text))
            self.reply.send_group_msg(msg.group_id, messages)
        elif msg.user_id:
            self.reply.send_private_msg(msg.user_id, [(Type.Msg.text, text)])
