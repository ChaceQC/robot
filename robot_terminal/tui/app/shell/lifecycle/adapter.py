from __future__ import annotations


class RobotTuiLifecycleAdapter:
    """RobotTui lifecycle 适配器。"""

    @staticmethod
    def mount(app: object) -> None:
        app.services.lifecycle.mount(
            mode_getter=lambda: app.mode,
            refresh_current=app.refresh_current,
            refresh_logs=app.refresh_logs,
            set_interval=app.set_interval,
        )
