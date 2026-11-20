from __future__ import annotations


CLI_COMMAND_NAMES = [
    "bot",
    "start",
    "stop",
    "restart",
    "status",
    "messages",
    "command",
    "plugin",
    "scheduler",
    "table",
    "tables",
    "help",
    "clear",
    "quit",
    "exit",
]

CLI_COMMAND_DESCRIPTIONS = [
    ("bot start / start", "在当前 CLI 后台启动 Bot"),
    ("bot stop / stop", "停止当前 CLI 后台 Bot"),
    ("bot restart / restart", "按最新配置重启后台 Bot。更新代码后需重启 CLI"),
    ("bot status / status", "查看 Bot 运行状态"),
    ("messages", "进入 message 实时日志 TUI；TUI 内可切换到 command/all"),
    ("command", "进入 command 实时日志 TUI；TUI 内可切换到 messages/all"),
    ("plugin", "进入插件管理 TUI"),
    ("scheduler", "查看在线定时任务，支持暂停、恢复和删除"),
    ("table <表名>", "进入 SQLite 业务表 TUI"),
    ("tables", "列出可管理表名"),
    ("clear", "清屏"),
    ("quit / exit", "退出"),
]

CLI_COMMAND_HINTS = {
    "bot": "子命令：start、stop、restart、status（按 Tab 补全）",
    "start": "无参数：启动 bot",
    "stop": "无参数：停止 bot",
    "restart": "无参数：按最新配置重启后台 Bot。更新代码后需重启 CLI",
    "status": "无参数：查看 bot 状态",
    "messages": "无参数：进入 message 实时日志 TUI；TUI 内按 o 看 command，按 a 看 all",
    "command": "无参数：进入 command 实时日志 TUI；TUI 内按 m 看 messages，按 a 看 all",
    "plugin": "无参数：进入插件管理 TUI；TUI 内 e 修改启用配置、l 请求重载、c 清除重载标记",
    "scheduler": "无参数：进入定时任务 TUI，离线快照用 table scheduled_state 查看",
    "tables": "无参数：列出可管理表名",
    "help": "无参数：显示帮助",
    "clear": "无参数：清屏",
    "quit": "无参数：退出 CLI",
    "exit": "无参数：退出 CLI",
}
