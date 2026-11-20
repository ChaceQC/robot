from __future__ import annotations

from robot_core.observability import logger as robot_logger
from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.app.refresh_facade import TuiAppRefreshFacade
from robot_terminal.tui_core.app.services import create_default_tui_services


class RobotTuiServiceAssembler:
    """RobotTui 服务与刷新门面装配器。"""

    @staticmethod
    def assemble(app: object, *, db: DbManager) -> None:
        app.services = create_default_tui_services(
            db=db,
            query_one=app.query_one,
            detail_updater=app.update_detail,
            rows_updater=app.update_rows,
            call_after_refresh=app.call_after_refresh,
            log_bus=robot_logger.log_bus,
        )
        app.refresh_facade = TuiAppRefreshFacade(
            services=app.services,
            mode_getter=lambda: app.mode,
            mode_setter=lambda value: setattr(app, "mode", value),
            table_name_getter=lambda: app.table_name,
            log_channel_getter=lambda: app.log_channel,
            rows_getter=lambda: app.rows,
        )
