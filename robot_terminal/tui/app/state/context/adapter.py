from __future__ import annotations

from robot_terminal.tui_core.actions.context import TuiActionContext


class RuntimeActionContextAdapter:
    """RobotTui runtime action context 适配器。"""

    @staticmethod
    def action_context(app: object) -> TuiActionContext:
        return app.services.action_contexts.create(
            mode=app.mode,
            table_name=app.table_name,
            log_channel=app.log_channel,
            data=app.services.widget_resolver.data(),
            rows=app.rows,
        )
