from __future__ import annotations


class TableStatusPresenter:
    """SQLite 业务表页面状态栏文案。"""

    @staticmethod
    def text() -> str:
        return (
            "q 退出 | r 刷新 | Tab 切表 | m/o/a 日志 | p 插件 | f 小功能 | "
            "e 启/停 | l 标记重载 | c 清除重载 | n 新增 | u 编辑 | d 删除 | Ctrl+U/D 详情"
        )
