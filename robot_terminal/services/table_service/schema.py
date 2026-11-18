from __future__ import annotations

from robot_terminal.services.shared import BUSINESS_TABLES, EXCLUDED_TABLES


class TerminalTableSchemaGuard:
    """终端业务表访问校验。"""

    def ensure_business_table(self, table: str) -> None:
        if table in EXCLUDED_TABLES:
            raise ValueError(f"{table} 是日志/统计或系统表，不允许通过终端管理")
        if table not in BUSINESS_TABLES:
            raise ValueError(f"{table} 不在业务表白名单中")
