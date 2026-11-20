from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from robot_core.application.background import BackgroundExecutor
from robot_core.application.services import BotPluginCoordinator
from robot_core.commands.pipeline import CommandHandlerExecutionStep, CommandMatchStep, CommandPipeline, MessageStatsStep
from robot_core.commands.router import CommandRouter
from robot_core.commands.services import CommandExecutionService, CommandReplyService, MessageStatsRecorder
from robot_core.configuration.config import Config
from robot_core.events.pipeline import MessageEventPipeline
from robot_core.events.display_names import MessageDisplayNameResolver
from robot_core.events.replies import MessageReplyResolver
from robot_core.notifications import EmailNotifier
from robot_core.persistence.storage import SQLiteStorage
from robot_core.security.permissions import PermissionService
from robot_core.websocket.runtime import WebSocketRuntime
from robot_napcat.message.parser import RawEventParser
from robot_napcat.reply import Reply

if TYPE_CHECKING:
    from robot_core.application.bot import Bot


@dataclass(slots=True)
class BotBaseServices:
    config: Config
    storage: SQLiteStorage
    reply: Reply
    background_executor: BackgroundExecutor
    display_names: MessageDisplayNameResolver
    reply_resolver: MessageReplyResolver
    email_notifier: EmailNotifier
    permission_service: PermissionService
    command_router: CommandRouter
    command_pipeline: CommandPipeline
    stats_recorder: MessageStatsRecorder
    reply_service: CommandReplyService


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
        display_names = MessageDisplayNameResolver(reply.cache)
        reply_resolver = MessageReplyResolver(reply)
        email_notifier = EmailNotifier(config.email)
        permission_service = PermissionService(storage=storage, config=config)
        command_router = CommandRouter(permission_service)
        stats_recorder = MessageStatsRecorder(storage)
        command_executor = CommandExecutionService()
        command_pipeline = CommandPipeline(
            [
                MessageStatsStep(stats_recorder),
                CommandMatchStep(command_router),
                CommandHandlerExecutionStep(command_executor),
            ]
        )
        return BotBaseServices(
            config=config,
            storage=storage,
            reply=reply,
            background_executor=BackgroundExecutor(),
            display_names=display_names,
            reply_resolver=reply_resolver,
            email_notifier=email_notifier,
            permission_service=permission_service,
            command_router=command_router,
            command_pipeline=command_pipeline,
            stats_recorder=stats_recorder,
            reply_service=CommandReplyService(reply),
        )

    @staticmethod
    def create_event_pipeline(
        *,
        display_names: MessageDisplayNameResolver,
        reply_resolver: MessageReplyResolver,
        command_executor: CommandPipeline,
    ) -> MessageEventPipeline:
        return MessageEventPipeline(
            parser=RawEventParser(),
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
