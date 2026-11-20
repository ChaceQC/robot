from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from robot_core.application.factory import BotServiceFactory
from robot_core.application.scheduler_admin import SchedulerAdmin
from robot_core.observability import logger
from robot_core.persistence.storage import SQLiteStorage
from robot_core.persistence.storage.singleton import bind_storage, unbind_storage
from robot_core.plugins.runtime.manager import PluginManager
from robot_napcat.api.utils import bind_reply, unbind_reply


class Bot:
    def __init__(
        self,
        service_factory: BotServiceFactory | None = None,
        *,
        storage: SQLiteStorage | None = None,
    ) -> None:
        self.service_factory = service_factory or BotServiceFactory()
        services = self.service_factory.create_base_services(storage)
        self._owns_storage = storage is None
        self._lifecycle_lock = threading.RLock()
        self._stopping = threading.Event()
        self._closed = False
        self.config = services.config
        self.storage = services.storage
        self.reply = services.reply
        self.background_executor = services.background_executor
        self.scheduler_admin = SchedulerAdmin()
        self.email_notifier = services.email_notifier
        self.message_display_names = services.display_names
        self.message_reply_resolver = services.reply_resolver
        self.permission_service = services.permission_service
        self.command_router = services.command_router
        self.stats_recorder = services.stats_recorder
        self.reply_service = services.reply_service
        self.event_pipeline = self.service_factory.create_event_pipeline(
            display_names=self.message_display_names,
            reply_resolver=self.message_reply_resolver,
            command_executor=services.command_pipeline,
        )
        self.websocket_runtime = self.service_factory.create_websocket_runtime(
            self,
            email_notifier=self.email_notifier,
        )
        self.plugin_coordinator = self.service_factory.create_plugin_coordinator(self, self.plugin_dir)

    def thread_safe_send(self, data: dict[str, Any]) -> None:
        self.websocket_runtime.thread_safe_send(data)

    def process_pipeline(self, raw_json: str, submitted_at: float | None = None) -> None:
        if self._stopping.is_set():
            return
        result = self.event_pipeline.process(raw_json, submitted_at)
        if self._stopping.is_set():
            return
        if result == "offline":
            self.websocket_runtime.request_reconnect("收到 QQ 离线事件")
        elif result == "accepted":
            self.websocket_runtime.mark_recovered()

    def run(self) -> None:
        try:
            with self._lifecycle_lock:
                if self._stopping.is_set():
                    return
                logger.configure(self.config.settings.log_level)
                self.load_plugins()
                self.stats_recorder.start()
                self.plugin_coordinator.start()
            self.websocket_runtime.run(self.stop)
        finally:
            self.shutdown()

    def stop(self) -> None:
        with self._lifecycle_lock:
            if self._stopping.is_set():
                return
            self._stopping.set()
            self.background_executor.stop_accepting()
            self.websocket_runtime.stop_dispatch()
            try:
                self.plugin_coordinator.shutdown()
            finally:
                try:
                    self.websocket_runtime.drain_events()
                    self.background_executor.shutdown()
                finally:
                    self.websocket_runtime.stop()

    def shutdown(self) -> None:
        try:
            self.stop()
        finally:
            with self._lifecycle_lock:
                if not self._closed:
                    self._closed = True
                    self.stats_recorder.close()
                    unbind_reply(self.reply)
                    unbind_storage(self.storage)
                    self.reply.session.close()
                    if self._owns_storage:
                        self.storage.close()

    @property
    def running(self) -> bool:
        return self.websocket_runtime.running

    @property
    def self_id(self) -> str:
        return self.config.self_id

    @property
    def owner_id(self) -> str:
        return self.config.owner_id

    @property
    def ws_url(self) -> str:
        return self.config.ws_url

    @property
    def http_url(self) -> str:
        return self.config.http_url

    @property
    def database_path(self) -> Path:
        return self.config.database_path

    @property
    def plugin_dir(self) -> Path:
        return self.config.plugin_dir

    @property
    def auto_install_dependencies(self) -> bool:
        return self.config.auto_install_dependencies

    @property
    def plugin_manager(self) -> PluginManager | None:
        return self.plugin_coordinator.manager

    def load_plugins(self, plugin_dir: str | Path | None = None) -> PluginManager:
        if self.plugin_manager is not None:
            return self.plugin_manager
        bind_reply(self.reply)
        bind_storage(self.storage)
        return self.plugin_coordinator.load_plugins(plugin_dir or self.plugin_dir)
