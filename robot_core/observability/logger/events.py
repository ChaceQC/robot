from __future__ import annotations

import contextvars
import logging
import threading
from collections import deque
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Iterator


@dataclass(slots=True)
class LogEvent:
    channel: str
    level: str
    message: str
    created: float
    logger_name: str
    event_id: int = 0
    raw_event: bool = False


class LogBus:
    """内存日志事件总线。"""

    def __init__(self, maxlen: int = 2000) -> None:
        self._events: deque[LogEvent] = deque(maxlen=maxlen)
        self._lock = threading.RLock()
        self._next_event_id = 1
        self._subscribers: dict[int, Callable[[LogEvent], None]] = {}
        self._next_subscriber_id = 1
        self._batch_events: contextvars.ContextVar[list[LogEvent] | None] = contextvars.ContextVar(
            f"robot_log_batch_{id(self)}",
            default=None,
        )

    @staticmethod
    def channel_for(record: logging.LogRecord) -> str:
        name = record.name
        if name.startswith("robot.command") or name.startswith("robot.plugin"):
            return "command"
        if name.startswith("robot.message") or "【接收消息】" in record.getMessage() or "【发送消息】" in record.getMessage():
            return "message"
        return "system"

    def publish(self, event: LogEvent) -> None:
        batch = self._batch_events.get()
        if batch is not None:
            batch.append(event)
            return
        self.publish_many([event])

    def publish_many(self, events: list[LogEvent]) -> None:
        if not events:
            return
        with self._lock:
            for event in events:
                event.event_id = self._next_event_id
                self._next_event_id += 1
                self._events.append(event)
            subscribers = list(self._subscribers.values())
        for event in events:
            for subscriber in subscribers:
                try:
                    subscriber(event)
                except Exception:
                    # 日志发布不能被 UI 订阅者异常反向打断。
                    pass

    @contextmanager
    def batch(self) -> Iterator[None]:
        """把当前上下文内的日志暂存，退出时作为连续批次发布。"""

        active_batch = self._batch_events.get()
        if active_batch is not None:
            yield
            return

        events: list[LogEvent] = []
        token = self._batch_events.set(events)
        try:
            yield
        finally:
            self._batch_events.reset(token)
            self.publish_many(events)

    def subscribe(self, subscriber: Callable[[LogEvent], None]) -> Callable[[], None]:
        """订阅新增日志事件，返回取消订阅函数。"""

        with self._lock:
            subscriber_id = self._next_subscriber_id
            self._next_subscriber_id += 1
            self._subscribers[subscriber_id] = subscriber

        def unsubscribe() -> None:
            with self._lock:
                self._subscribers.pop(subscriber_id, None)

        return unsubscribe

    def tail(self, channel: str = "all", limit: int = 80) -> list[LogEvent]:
        with self._lock:
            events = list(self._events)
        if channel != "all":
            if channel == "command":
                events = [event for event in events if event.channel in {"command"}]
            elif channel == "message":
                events = [event for event in events if event.channel == "message"]
            else:
                events = [event for event in events if event.channel == channel]
        return events[-limit:]

    def clear(self, channel: str = "all") -> None:
        with self._lock:
            if channel == "all":
                self._events.clear()
            else:
                self._events = deque(
                    (event for event in self._events if event.channel != channel),
                    maxlen=self._events.maxlen,
                )
