from __future__ import annotations


CLI_COMMAND_NAMES = [
    "start",
    "stop",
    "restart",
    "status",
    "messages",
    "command",
    "plugin",
    "table",
    "tables",
    "help",
    "clear",
    "quit",
    "exit",
]

CLI_COMMAND_DESCRIPTIONS = [
    ("start", "在当前 CLI 后台启动 bot"),
    ("stop", "停止当前 CLI 后台 bot"),
    ("restart", "重启后台 bot，并重新加载 bot/插件代码"),
    ("status", "查看 bot 运行状态"),
    ("messages", "进入 message 实时日志 TUI；TUI 内可切换到 command/all"),
    ("command", "进入 command 实时日志 TUI；TUI 内可切换到 messages/all"),
    ("plugin", "进入插件管理 TUI"),
    ("table <表名>", "进入 SQLite 业务表 TUI"),
    ("tables", "列出可管理表名"),
    ("clear", "清屏"),
    ("quit / exit", "退出"),
]

CLI_COMMAND_HINTS = {
    "start": "无参数：启动 bot",
    "stop": "无参数：停止 bot",
    "restart": "无参数：停止并重新启动 bot，清理 bot/插件 import 缓存后加载最新代码",
    "status": "无参数：查看 bot 状态",
    "messages": "无参数：进入 message 实时日志 TUI；TUI 内按 o 看 command，按 a 看 all",
    "command": "无参数：进入 command 实时日志 TUI；TUI 内按 m 看 messages，按 a 看 all",
    "plugin": "无参数：进入插件管理 TUI；TUI 内 e 修改启用配置、l 请求重载、c 清除重载标记",
    "tables": "无参数：列出可管理表名",
    "help": "无参数：显示帮助",
    "clear": "无参数：清屏",
    "quit": "无参数：退出 CLI",
    "exit": "无参数：退出 CLI",
}
