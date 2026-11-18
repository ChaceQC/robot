from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from robot_core.observability import logger
from robot_core.application.services import BotPluginCoordinator
from robot_core.configuration.config import Config
from robot_core.events.pipeline import MessageEventPipeline
from robot_core.events.display_names import MessageDisplayNameResolver
from robot_core.events.replies import MessageReplyResolver
from robot_core.notifications import EmailNotifier
from robot_core.persistence.storage import SQLiteStorage, get_storage
from robot_core.websocket.runtime import WebSocketRuntime
from robot_napcat.reply import Reply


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

    def create_base_services(self) -> BotBaseServices:
        config = Config()
        logger.configure(config.settings.log_level)
        storage = get_storage()
        reply = Reply()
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
