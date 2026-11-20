from __future__ import annotations


class TableStatusPresenter:
    """SQLite 业务表页面状态栏文案。"""

    @staticmethod
    def text() -> str:
        return (
            "q 退出 | r 刷新 | Tab 切表 | m/o/a 日志 | p 插件 | f 小功能 | "
            "Ctrl+U/D 详情"
        )
