from __future__ import annotations

from robot_core.commands.models import CommandEntry, CommandHandler, CommandTrigger, CmdType
from robot_core.commands.pipeline import CommandHandlerExecutionStep, CommandMatchStep, CommandPipeline, MessageStatsStep
from robot_core.commands.router import CommandRouter
from robot_core.commands.services import CommandExecutionService, CommandReplyService, MessageStatsRecorder
from robot_core.configuration.config import Config
from robot_core.security.permissions import Permission, PermissionService
from robot_core.persistence.storage import SQLiteStorage
from robot_napcat.message import Message
from robot_napcat.reply import Reply


class Command(PermissionService):
    """命令处理 Facade。

    权限策略在 `PermissionService`，命令匹配在 `CommandRouter`。
    发言统计、handler 执行和通用回复分别在 command services 中实现。
    """

    CmdType = CmdType
    Permission = Permission

    def __init__(
        self,
        storage: SQLiteStorage | None = None,
        reply: Reply | None = None,
        config: Config | None = None,
    ) -> None:
        super().__init__(storage, config)
        self.reply = reply if reply is not None else Reply(self.config)
        self.command_router = CommandRouter(self)
        self.stats_recorder = MessageStatsRecorder(self.storage)
        self.command_executor = CommandExecutionService()
        self.reply_service = CommandReplyService(self.reply)
        self.command_pipeline = CommandPipeline(
            [
                MessageStatsStep(self.stats_recorder),
                CommandMatchStep(self.command_router),
                CommandHandlerExecutionStep(self.command_executor),
            ]
        )

    @property
    def _entries(self) -> list[CommandEntry]:
        return self.command_router.entries

    def add_cmd(
        self,
        cmd_type: str,
        cmd_func: CommandHandler,
        cmd: CommandTrigger = None,
        permission: str = Permission.owner,
        *,
        plugin: str = "core",
        feature: str = "default",
    ) -> None:
        self.command_router.add(cmd_type, cmd_func, cmd, permission, plugin=plugin, feature=feature)

    def remove_plugin_commands(self, plugin: str) -> int:
        return self.command_router.remove_plugin_commands(plugin)

    def execute(self, msg: Message) -> None:
        self.command_pipeline.execute(msg)

    def shutdown(self) -> None:
        self.stats_recorder.close()

    def is_command(self, msg: Message) -> list[CommandEntry]:
        return self.command_router.match(msg)

    def reply_text(self, msg: Message, text: str, *, at: bool = False) -> None:
        self.reply_service.reply_text(msg, text, at=at)
