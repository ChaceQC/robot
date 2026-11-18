from __future__ import annotations


class RuntimeRefreshFacadeAdapter:
    """RobotTui runtime refresh facade 适配器。"""

    @staticmethod
    def refresh_current(app: object) -> None:
        app.refresh_facade.refresh_current()

    @staticmethod
    def refresh_table(app: object) -> None:
        app.refresh_facade.refresh_table()

    @staticmethod
    def refresh_logs(app: object, *, preserve_cursor: bool = False) -> None:
        app.refresh_facade.refresh_logs(preserve_cursor=preserve_cursor)

    @staticmethod
    def update_status(app: object) -> None:
        app.refresh_facade.update_status()
