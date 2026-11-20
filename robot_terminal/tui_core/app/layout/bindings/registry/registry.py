from __future__ import annotations

from textual.binding import Binding


TUI_BINDINGS = [
    Binding("q", "quit", "退出"),
    Binding("escape", "quit", "退出"),
    Binding("r", "refresh", "刷新"),
    Binding("tab", "next_view", "切换"),
    Binding("m", "logs_message", "message"),
    Binding("o", "logs_command", "command"),
    Binding("a", "logs_all", "all"),
    Binding("p", "plugins", "插件"),
    Binding("f", "plugin_features", "小功能"),
    Binding("e", "toggle_plugin", "配置启停"),
    Binding("l", "reload_plugin", "请求重载"),
    Binding("c", "context_clear", "清除"),
    Binding("n", "add_row", "新增"),
    Binding("u", "edit_row", "编辑"),
    Binding("d", "delete_row", "删除"),
    Binding("ctrl+u", "detail_page_up", "详情上翻"),
    Binding("ctrl+d", "detail_page_down", "详情下翻"),
]
