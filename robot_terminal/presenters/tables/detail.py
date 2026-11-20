from __future__ import annotations

from typing import Any

from rich.text import Text

from robot_terminal.presenters.tables.constants import PLUGIN_STATUS_LABELS, PLUGIN_TABLES
from robot_terminal.services.shared import TABLE_COLUMNS, fmt_cell, fmt_ts


class TableDetailPresenter:
    """SQLite 业务表详情展示模型。"""

    @staticmethod
    def detail(table_name: str, row: dict[str, Any] | None) -> tuple[str, Text]:
        title = f"{table_name} 详情"
        text = Text()
        if row:
            labels = PLUGIN_STATUS_LABELS if table_name in PLUGIN_TABLES else {}
            ordered_keys = TABLE_COLUMNS.get(table_name, list(row.keys()))
            ordered_keys = [*ordered_keys, *[key for key in row.keys() if key not in ordered_keys]]
            for key in ordered_keys:
                value = row.get(key)
                if key.endswith("_at") or key in {"created_at", "updated_at", "last_time"}:
                    value = fmt_ts(value)
                text.append(labels.get(key, key), style="cyan")
                text.append(f"  {fmt_cell(value, max_len=4000)}\n")
        else:
            text.append("无数据\n")

        if table_name in PLUGIN_TABLES:
            text.append("\n快捷键：e 修改启用配置，l 请求重载，c 清除本行重载标记", style="yellow")
        elif table_name == "scheduled_state":
            text.append("\n只读快照。请使用 CLI 的 scheduler 或 QQ 的 #定时消息 管理任务。", style="yellow")
        else:
            text.append("\n快捷键：n 新增，u 编辑，d 删除", style="yellow")
        return title, text
