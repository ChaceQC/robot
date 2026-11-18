from __future__ import annotations


class RuntimeRefreshActionInvoker:
    """RobotTui runtime refresh action 调用器。"""

    @staticmethod
    def refresh(app: object) -> None:
        app.refresh_current()
