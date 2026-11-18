from __future__ import annotations


class LogStatusPresenter:
    """日志页面状态栏文案。"""

    @staticmethod
    def text() -> str:
        return (
            "q 退出 | 点击/Enter 选中/取消 | 未选中自动跳末尾 | r 刷新 | "
            "Tab 切换日志 | m message | o command | a all | c 清空当前日志 | Ctrl+U/D 滚动详情"
        )
