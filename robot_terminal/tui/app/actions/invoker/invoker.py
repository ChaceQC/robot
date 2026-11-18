from __future__ import annotations

from robot_terminal.tui.app.actions.form import TableRowFormScreen


class RuntimeActionInvoker:
    """RobotTui runtime action 调用器。"""

    @staticmethod
    def toggle_plugin(app: object) -> None:
        app.apply_action_result(app.services.action_coordinator.toggle_plugin(app.action_context()))

    @staticmethod
    def reload_plugin(app: object) -> None:
        app.apply_action_result(app.services.action_coordinator.reload_plugin(app.action_context()))

    @staticmethod
    def context_clear(app: object) -> None:
        app.apply_action_result(app.services.action_coordinator.context_clear(app.action_context()))

    @staticmethod
    def delete_row(app: object) -> None:
        app.apply_action_result(app.services.action_coordinator.delete_row(app.action_context()))

    @staticmethod
    def add_row(app: object) -> None:
        if app.mode != "table":
            return
        try:
            fields = app.services.db.editable_fields(app.table_name)
            values = app.services.db.form_defaults(app.table_name)
        except Exception as exc:
            app.notify(str(exc), severity="error")
            return

        def on_submit(submitted: dict[str, str] | None) -> None:
            if submitted is None:
                return
            try:
                app.apply_action_result(app.services.action_coordinator.add_row(app.action_context(), submitted))
            except Exception as exc:
                app.notify(str(exc), severity="error")

        app.push_screen(
            TableRowFormScreen(
                title=f"新增 {app.table_name}",
                fields=fields,
                values=values,
            ),
            callback=on_submit,
        )

    @staticmethod
    def edit_row(app: object) -> None:
        if app.mode != "table":
            return
        context = app.action_context()
        if context.row is None:
            app.notify("没有可编辑的选中行", severity="warning")
            return
        try:
            fields = app.services.db.editable_fields(app.table_name)
            values = app.services.db.form_values(app.table_name, context.row)
        except Exception as exc:
            app.notify(str(exc), severity="error")
            return

        def on_submit(submitted: dict[str, str] | None) -> None:
            if submitted is None:
                return
            try:
                app.apply_action_result(app.services.action_coordinator.edit_row(context, submitted))
            except Exception as exc:
                app.notify(str(exc), severity="error")

        app.push_screen(
            TableRowFormScreen(
                title=f"编辑 {app.table_name}",
                fields=fields,
                values=values,
            ),
            callback=on_submit,
        )
