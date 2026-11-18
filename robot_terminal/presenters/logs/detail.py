from __future__ import annotations

from typing import Any

from rich.text import Text

from robot_terminal.services.shared import append_raw_split


class LogDetailPresenter:
    """日志详情展示模型。"""

    @staticmethod
    def detail(
        channel: str,
        row: dict[str, Any] | None,
        selected_event_id: int | None,
    ) -> tuple[str, Text]:
        locked = bool(row and row.get("event_id") == selected_event_id)
        title = f"{channel} 日志详情" + ("（已选中）" if locked else "（跟随末尾）")
        if not row:
            return title, Text("无日志；先在 CLI 中执行 start，或等待机器人产生日志。")

        text = Text()
        for key in ["time", "level", "channel", "source"]:
            text.append(key, style="cyan")
            text.append(f"  {row[key]}\n")
        text.append("\nmessage\n", style="yellow")
        if row.get("alert"):
            text.append(str(row["message"]), style="red")
        elif row.get("raw_event"):
            text.append(str(row["message"]), style="bright_black")
        else:
            append_raw_split(text, row["message"])
        return title, text
