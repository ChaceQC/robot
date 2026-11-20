from __future__ import annotations

from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from threading import Event, RLock
from typing import Any


class BackgroundExecutor:
    """每次运行独立的后台线程池，只接收有工作线程可用的任务。"""

    def __init__(self, max_workers: int = 32) -> None:
        self._pool = ThreadPoolExecutor(max_workers=max_workers, thread_name_prefix="robot-background")
        self._max_workers = max_workers
        self._accepting = True
        self._lock = RLock()
        self._active: dict[Future[Any], Event | None] = {}

    def submit[T](
        self, function: Callable[..., T], /, *args: Any, cancel_event: Event | None = None,
    ) -> Future[T] | None:
        with self._lock:
            if not self._accepting or len(self._active) >= self._max_workers:
                return None
            future = self._pool.submit(function, *args)
            self._active[future] = cancel_event
            future.add_done_callback(self._forget)
            return future

    def _forget(self, future: Future[Any]) -> None:
        with self._lock:
            del self._active[future]

    @property
    def active_count(self) -> int:
        with self._lock:
            return len(self._active)

    def request_cancel(self, future: Future[Any]) -> bool:
        """给运行中的任务发出取消信号，由任务继续做业务收尾。"""
        with self._lock:
            cancel_event = self._active.get(future)
            if cancel_event is None:
                return False
            cancel_event.set()
            return True

    def stop_accepting(self) -> None:
        with self._lock:
            self._accepting = False

    def shutdown(self) -> None:
        self.stop_accepting()
        self._pool.shutdown(wait=True)
