from __future__ import annotations


class RuntimeDetailRenderer:
    """RobotTui runtime 详情渲染适配器。"""

    @staticmethod
    def resolve_row(app: object, idx: int | None) -> dict | None:
        index = 0 if idx is None else idx
        return app.rows[index] if app.rows and 0 <= index < len(app.rows) else None

    @classmethod
    def update_detail(cls, app: object, idx: int | None = None) -> None:
        row = cls.resolve_row(app, idx)
        widgets = app.services.widget_resolver.detail()
        app.services.detail_view.render(
            title_widget=widgets.title,
            detail_widget=widgets.content,
            mode=app.mode,
            log_channel=app.log_channel,
            table_name=app.table_name,
            row=row,
            selected_event_id=app.services.log_state.selected_event_id,
        )
