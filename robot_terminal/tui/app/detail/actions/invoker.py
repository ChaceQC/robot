from __future__ import annotations


class RuntimeDetailActionInvoker:
    """RobotTui runtime detail action 调用器。"""

    @staticmethod
    def page_up(app: object) -> None:
        app.apply_detail_scroll_command(app.services.detail_actions.page_up())

    @staticmethod
    def page_down(app: object) -> None:
        app.apply_detail_scroll_command(app.services.detail_actions.page_down())
