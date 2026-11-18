from __future__ import annotations

from typing import Any

from rich.text import Text

from robot_terminal.services.shared import TABLE_COLUMNS, fmt_cell, fmt_ts


class TableDetailPresenter:
    """SQLite 业务表详情展示模型。"""

    @staticmethod
    def detail(table_name: str, row: dict[str, Any] | None) -> tuple[str, Text]:
        title = f"{table_name} 详情"
        if not row:
            return title, Text("无数据")

        text = Text()
        ordered_keys = TABLE_COLUMNS.get(table_name, list(row.keys()))
        ordered_keys = [*ordered_keys, *[key for key in row.keys() if key not in ordered_keys]]
        for key in ordered_keys:
            value = row.get(key)
            if key.endswith("_at") or key in {"created_at", "updated_at", "last_time"}:
                value = fmt_ts(value)
            text.append(str(key), style="cyan")
            text.append(f"  {fmt_cell(value, max_len=4000)}\n")

        if table_name == "plugin_state":
            text.append("\n快捷键：e 启用/禁用，l 标记重载，c 清除重载，n 新增，u 编辑，d 删除", style="yellow")
        elif table_name == "plugin_features":
            text.append("\n快捷键：e 启用/禁用小功能，l 标记小功能重载，c 清除小功能重载，n 新增，u 编辑，d 删除", style="yellow")
        else:
            text.append("\n快捷键：n 新增，u 编辑，d 删除", style="yellow")
        return title, text
