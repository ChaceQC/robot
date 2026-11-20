from __future__ import annotations

from robot_terminal.services.shared import BUSINESS_TABLES


class CliCompletionPresenter:
    """PromptToolkit 补全树展示模型。"""

    @staticmethod
    def tree() -> dict[str, object]:
        return {
            "bot": {"start": None, "stop": None, "restart": None, "status": None},
            "start": None,
            "stop": None,
            "restart": None,
            "status": None,
            "messages": None,
            "command": None,
            "plugin": None,
            "scheduler": None,
            "table": {name: None for name in BUSINESS_TABLES},
            "tables": None,
            "help": None,
            "clear": None,
            "quit": None,
            "exit": None,
        }
