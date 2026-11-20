from __future__ import annotations

from dataclasses import dataclass, field
from threading import Lock

from robot_core.commands.matchers import CommandMatcherRegistry
from robot_core.observability import logger
from robot_core.commands.models import CommandEntry, CommandHandler, CommandTrigger, CmdType
from robot_core.events.model import Event
from robot_core.foundation.exceptions import CaptExceptions, ErrorType
from robot_core.foundation.types import Type
from robot_core.security.permissions import Permission, PermissionService
from robot_napcat.message import Message


log = logger.get_logger("command")


@dataclass(slots=True)
class _TextPrefixNode:
    entries: list[CommandEntry] = field(default_factory=list)
    children: dict[str, _TextPrefixNode] = field(default_factory=dict)


class _CommandIndex:
    """按消息类型和文本前缀索引命令候选项。"""

    def __init__(self) -> None:
        self.text_root = _TextPrefixNode()
        self.by_type: dict[str, list[CommandEntry]] = {}
        self.order: dict[int, int] = {}

    def rebuild(self, entries: list[CommandEntry]) -> None:
        self.text_root = _TextPrefixNode()
        self.by_type.clear()
        self.order.clear()
        for index, entry in enumerate(entries):
            self.add(entry, index)

    def add(self, entry: CommandEntry, order: int) -> None:
        self.order[id(entry)] = order
        if entry.cmd_type == CmdType.text:
            if isinstance(entry.trigger, str):
                self._add_text_prefix(entry.trigger, entry)
            return
        self.by_type.setdefault(entry.cmd_type, []).append(entry)

    def candidates(self, msg: Event) -> list[CommandEntry]:
        found: dict[int, CommandEntry] = {}
        if msg.is_message:
            for entry in self.by_type.get(CmdType.message, ()):
                found[id(entry)] = entry
            for entry in self.by_type.get(CmdType.re, ()):
                found[id(entry)] = entry
            for entry in self.by_type.get(CmdType.at, ()):
                found[id(entry)] = entry
            for segment in msg.messages:
                if segment.get("type") != Type.Msg.text:
                    continue
                data = segment.get("data") if isinstance(segment.get("data"), dict) else {}
                self._collect_text_prefixes(str(data.get("text", "")).lstrip(), found)
        else:
            event_types = {
                value
                for value in (msg.notice_type, msg.sub_type, msg.request_type)
                if value
            }
            for event_type in event_types:
                for entry in self.by_type.get(event_type, ()):
                    found[id(entry)] = entry
        return sorted(found.values(), key=lambda entry: self.order[id(entry)])

    def _add_text_prefix(self, prefix: str, entry: CommandEntry) -> None:
        node = self.text_root
        for character in prefix:
            node = node.children.setdefault(character, _TextPrefixNode())
        node.entries.append(entry)

    def _collect_text_prefixes(self, text: str, found: dict[int, CommandEntry]) -> None:
        node = self.text_root
        for entry in node.entries:
            found[id(entry)] = entry
        for character in text:
            node = node.children.get(character)
            if node is None:
                return
            for entry in node.entries:
                found[id(entry)] = entry


class CommandRouter:
    """命令路由器。

    负责命令注册、按插件移除、事件匹配、权限过滤、去重和命中日志。
    不负责 handler 执行，也不负责发言统计。
    """

    def __init__(self, permission_service: PermissionService, matcher_registry: CommandMatcherRegistry | None = None) -> None:
        self.permission_service = permission_service
        self.matcher_registry = matcher_registry or CommandMatcherRegistry()
        self._use_index = matcher_registry is None
        self.entries: list[CommandEntry] = []
        self.index = _CommandIndex()
        self._index_lock = Lock()

    def add(
        self,
        cmd_type: str,
        cmd_func: CommandHandler,
        cmd: CommandTrigger = None,
        permission: str = Permission.owner,
        *,
        plugin: str = "core",
        feature: str = "default",
    ) -> None:
        if not callable(cmd_func):
            raise CaptExceptions(ErrorType.Args_Error, "命令处理器不可调用")
        entry = CommandEntry(
            cmd_type=cmd_type,
            handler=cmd_func,
            trigger=cmd,
            permission=permission,
            plugin=plugin,
            feature=feature,
        )
        with self._index_lock:
            self.entries.append(entry)
            self.index.add(entry, len(self.entries) - 1)

    def remove_plugin_commands(self, plugin: str) -> int:
        with self._index_lock:
            before = len(self.entries)
            self.entries = [entry for entry in self.entries if entry.plugin != plugin]
            removed = before - len(self.entries)
            if removed:
                self.index.rebuild(self.entries)
        if removed:
            log.info("已移除插件命令 plugin=%s count=%s", plugin, removed)
        return removed

    def match(self, msg: Message) -> list[CommandEntry]:
        if not self.permission_service.can_execute(msg):
            return []

        matched: list[CommandEntry] = []
        with self._index_lock:
            candidates = self.index.candidates(msg) if self._use_index else list(self.entries)
        for entry in candidates:
            if not self.matcher_registry.matches(entry, msg):
                continue
            if msg.is_message and not self.permission_service.has_permission(entry.permission, msg.user_id):
                continue
            matched.append(entry)
        return self._dedupe_and_log(matched, msg)

    @staticmethod
    def _dedupe_and_log(matched: list[CommandEntry], msg: Message) -> list[CommandEntry]:
        deduped: list[CommandEntry] = []
        seen: set[tuple[str, str, str, str]] = set()
        for entry in matched:
            key = (entry.plugin, entry.feature, entry.handler.__name__, str(entry.trigger))
            if key in seen:
                continue
            seen.add(key)
            deduped.append(entry)
            log.info(
                "命中命令 plugin=%s feature=%s handler=%s trigger=%s msg=%s",
                entry.plugin,
                entry.feature,
                entry.handler.__name__,
                entry.trigger,
                msg.formated(),
            )
        return deduped
