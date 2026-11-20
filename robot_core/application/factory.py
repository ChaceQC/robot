from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from robot_core.application.services import BotPluginCoordinator
from robot_core.configuration.config import Config
from robot_core.events.pipeline import MessageEventPipeline
from robot_core.events.display_names import MessageDisplayNameResolver
from robot_core.events.replies import MessageReplyResolver
from robot_core.notifications import EmailNotifier
from robot_core.persistence.storage import SQLiteStorage
from robot_core.websocket.runtime import WebSocketRuntime
from robot_napcat.reply import Reply

if TYPE_CHECKING:
    from robot_core.application.bot import Bot


@dataclass(slots=True)
class BotBaseServices:
    config: Config
    storage: SQLiteStorage
    reply: Reply
    display_names: MessageDisplayNameResolver
    reply_resolver: MessageReplyResolver
    email_notifier: EmailNotifier


class BotServiceFactory:
    """Bot 运行服务装配工厂。"""

    def __init__(self, config: Config | None = None) -> None:
        self.config = config if config is not None else Config()

    def open_storage(self) -> SQLiteStorage:
        return SQLiteStorage(self.config.database_path)

    def create_bot(self, *, storage: SQLiteStorage | None = None) -> Bot:
        from robot_core.application.bot import Bot

        return Bot(self, storage=storage)

    def create_base_services(self, storage: SQLiteStorage | None = None) -> BotBaseServices:
        config = self.config
        storage = storage if storage is not None else self.open_storage()
        reply = Reply(config)
        display_names = MessageDisplayNameResolver(reply)
        reply_resolver = MessageReplyResolver(reply)
        email_notifier = EmailNotifier(config.email)
        return BotBaseServices(
            config=config,
            storage=storage,
            reply=reply,
            display_names=display_names,
            reply_resolver=reply_resolver,
            email_notifier=email_notifier,
        )

    @staticmethod
    def create_event_pipeline(
        *,
        display_names: MessageDisplayNameResolver,
        reply_resolver: MessageReplyResolver,
        command_executor: Any,
    ) -> MessageEventPipeline:
        return MessageEventPipeline(
            display_names=display_names,
            reply_resolver=reply_resolver,
            command_executor=command_executor,
        )

    @staticmethod
    def create_websocket_runtime(host: Any, *, email_notifier: EmailNotifier | None = None) -> WebSocketRuntime:
        return WebSocketRuntime(host, email_notifier=email_notifier)

    @staticmethod
    def create_plugin_coordinator(bot: Any, plugin_dir: str | Path) -> BotPluginCoordinator:
        return BotPluginCoordinator(bot, plugin_dir)
