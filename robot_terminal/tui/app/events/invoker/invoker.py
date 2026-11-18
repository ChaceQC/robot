from __future__ import annotations


class RuntimeRowEventInvoker:
    """RobotTui runtime row event 调用器。"""

    @staticmethod
    def highlighted(app: object, event: object):
        return app.services.row_events.highlighted(
            mode=app.mode,
            rows=app.rows,
            cursor_row=event.cursor_row,
            show_cursor=bool(getattr(event.data_table, "show_cursor", False)),
        )

    @staticmethod
    def selected(app: object, event: object):
        return app.services.row_events.selected(
            mode=app.mode,
            rows=app.rows,
            cursor_row=event.cursor_row,
        )

    @staticmethod
    def clicked(app: object, event: object):
        return app.services.row_events.clicked(
            mode=app.mode,
            rows=app.rows,
            cursor_row=event.cursor_row,
        )
