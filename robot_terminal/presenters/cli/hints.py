from __future__ import annotations

import shlex
from collections.abc import Mapping, Sequence

from robot_terminal.services.shared import BUSINESS_TABLES


class CliHintPresenter:
    """CLI 底部命令与参数提示。"""

    @staticmethod
    def hint(text: str, *, command_names: Sequence[str], command_hints: Mapping[str, str]) -> str:
        stripped = text.strip()
        if not stripped:
            return "命令: " + "  ".join(command_names)
        try:
            args = shlex.split(stripped)
        except ValueError:
            args = stripped.split()
        cmd = args[0].lower() if args else ""
        if cmd == "table":
            return CliHintPresenter._table_hint(args, text)
        return command_hints.get(cmd, "未知命令；可用命令: " + "  ".join(command_names))

    @staticmethod
    def _table_hint(args: list[str], text: str) -> str:
        if len(args) <= 1 and not text.endswith(" "):
            return "参数: table <表名>；按 Tab 显示可管理表"
        return "表名: " + "  ".join(BUSINESS_TABLES)
