from __future__ import annotations

from robot_terminal.tui_core.app.services.actions import TuiActionServices
from robot_terminal.tui_core.app.services.dependencies import TuiBaseDependencies
from robot_terminal.tui_core.app.services.models import TuiServices
from robot_terminal.tui_core.app.services.views import TuiViewServices


class TuiServicesAssembler:
    """TUI services 聚合装配器。"""

    def assemble(
        self,
        *,
        base: TuiBaseDependencies,
        actions: TuiActionServices,
        views: TuiViewServices,
    ) -> TuiServices:
        return TuiServices(
            db=base.db,
            log_presenter=base.log_presenter,
            table_presenter=base.table_presenter,
            log_state=base.log_state,
            table_actions=actions.table_actions,
            log_actions=actions.log_actions,
            action_contexts=actions.action_contexts,
            widget_resolver=actions.widget_resolver,
            action_coordinator=actions.action_coordinator,
            scroll_controller=views.scroll_controller,
            table_renderer=views.table_renderer,
            table_order=views.table_order,
            log_order=views.log_order,
            navigation=views.navigation,
            navigation_actions=views.navigation_actions,
            selection=views.selection,
            row_events=views.row_events,
            detail_actions=views.detail_actions,
            detail_view=views.detail_view,
            table_view=views.table_view,
            log_view=views.log_view,
            refresh_coordinator=views.refresh_coordinator,
            lifecycle=views.lifecycle,
        )
