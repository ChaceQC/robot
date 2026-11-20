from __future__ import annotations

from pathlib import Path
from typing import Any

from robot_core.application.factory import BotServiceFactory
from robot_core.commands.command import Command
from robot_core.plugins.runtime.manager import PluginManager


class Bot(Command):
    def __init__(self, service_factory: BotServiceFactory | None = None) -> None:
        self.service_factory = service_factory or BotServiceFactory()
        services = self.service_factory.create_base_services()
        self.config = services.config
        self.storage = services.storage
        self.reply = services.reply
        self.email_notifier = services.email_notifier
        self.message_display_names = services.display_names
        self.message_reply_resolver = services.reply_resolver
        super().__init__(self.storage, self.reply, self.config)
        self.event_pipeline = self.service_factory.create_event_pipeline(
            display_names=self.message_display_names,
            reply_resolver=self.message_reply_resolver,
            command_executor=self,
        )
        self.websocket_runtime = self.service_factory.create_websocket_runtime(
            self,
            email_notifier=self.email_notifier,
        )
        self.plugin_coordinator = self.service_factory.create_plugin_coordinator(self, self.plugin_dir)

    def thread_safe_send(self, data: dict[str, Any]) -> None:
        self.websocket_runtime.thread_safe_send(data)

    def process_pipeline(self, raw_json: str) -> None:
        result = self.event_pipeline.process(raw_json)
        if result == "offline":
            self.websocket_runtime.request_reconnect("收到 QQ 离线事件")
        elif result == "accepted":
            self.websocket_runtime.mark_recovered()

    def run(self) -> None:
        try:
            self.plugin_coordinator.start()
            self.websocket_runtime.run()
        finally:
            self.shutdown()

    def stop(self) -> None:
        try:
            self.plugin_coordinator.shutdown()
        finally:
            self.websocket_runtime.stop()

    def shutdown(self) -> None:
        try:
            self.plugin_coordinator.shutdown()
        finally:
            super().shutdown()

    @property
    def running(self) -> bool:
        return self.websocket_runtime.running

    @property
    def self_id(self) -> str:
        return self.config.self_id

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
        return self.plugin_coordinator.load_plugins(plugin_dir or self.plugin_dir)
