from __future__ import annotations

from collections.abc import Callable
from typing import Any

from robot_terminal.tui_core.app.lifecycle import TuiLifecycleController
from robot_terminal.tui_core.app.refresh_coordinator import create_default_refresh_coordinator
from robot_terminal.tui_core.app.services.dependencies import TuiBaseDependencies
from robot_terminal.tui_core.app.services.views.models import TuiViewServices
from robot_terminal.tui_core.detail.actions import TuiDetailActionController
from robot_terminal.tui_core.detail.view import create_default_detail_view_controller
from robot_terminal.tui_core.logs.row_events import TuiRowEventController
from robot_terminal.tui_core.logs.scroll import DataTableScrollController
from robot_terminal.tui_core.logs.view import TuiLogViewController
from robot_terminal.tui_core.navigation.actions import TuiNavigationActionController
from robot_terminal.tui_core.navigation.state import TuiNavigationController
from robot_terminal.tui_core.tables.renderer import DataTableRenderer
from robot_terminal.tui_core.tables.selection import TuiSelectionController
from robot_terminal.tui_core.tables.view import create_default_table_view_controller


class TuiViewServiceBuilder:
    """TUI view 层服务装配器。"""

    def build(
        self,
        *,
        base: TuiBaseDependencies,
        detail_updater: Callable[[int | None], None],
        rows_updater: Callable[[list[dict[str, Any]]], None],
        call_after_refresh: Callable[..., Any],
        log_bus: Any,
    ) -> TuiViewServices:
        scroll_controller = self.create_scroll_controller()
        table_renderer = self.create_table_renderer(base)
        table_order = base.table_presenter.table_order
        log_order = base.log_presenter.log_order
        navigation = self.create_navigation(table_order=table_order, log_order=log_order)
        navigation_actions = self.create_navigation_actions(navigation)
        selection = self.create_selection(base)
        row_events = self.create_row_events(selection)
        detail_actions = self.create_detail_actions()
        detail_view = self.create_detail_view(base)
        table_view = self.create_table_view(base=base, table_renderer=table_renderer)
        log_view = self.create_log_view(
            base=base,
            table_renderer=table_renderer,
            scroll_controller=scroll_controller,
            log_bus=log_bus,
            detail_updater=detail_updater,
            rows_updater=rows_updater,
            call_after_refresh=call_after_refresh,
        )
        refresh_coordinator = create_default_refresh_coordinator(
            table_presenter=base.table_presenter,
            log_presenter=base.log_presenter,
            table_view=table_view,
            log_view=log_view,
            rows_updater=rows_updater,
            detail_updater=detail_updater,
        )
        lifecycle = self.create_lifecycle()
        return TuiViewServices(
            scroll_controller=scroll_controller,
            table_renderer=table_renderer,
            table_order=table_order,
            log_order=log_order,
            navigation=navigation,
            navigation_actions=navigation_actions,
            selection=selection,
            row_events=row_events,
            detail_actions=detail_actions,
            detail_view=detail_view,
            table_view=table_view,
            log_view=log_view,
            refresh_coordinator=refresh_coordinator,
            lifecycle=lifecycle,
        )

    def create_scroll_controller(self) -> DataTableScrollController:
        return DataTableScrollController()

    def create_table_renderer(self, base: TuiBaseDependencies) -> DataTableRenderer:
        return DataTableRenderer(base.log_presenter, base.table_presenter)

    def create_navigation(
        self,
        *,
        table_order: list[str],
        log_order: list[str],
    ) -> TuiNavigationController:
        return TuiNavigationController(table_order=table_order, log_order=log_order)

    def create_navigation_actions(
        self,
        navigation: TuiNavigationController,
    ) -> TuiNavigationActionController:
        return TuiNavigationActionController(navigation)

    def create_selection(self, base: TuiBaseDependencies) -> TuiSelectionController:
        return TuiSelectionController(log_state=base.log_state)

    def create_row_events(self, selection: TuiSelectionController) -> TuiRowEventController:
        return TuiRowEventController(selection=selection)

    def create_detail_actions(self) -> TuiDetailActionController:
        return TuiDetailActionController()

    def create_detail_view(self, base: TuiBaseDependencies):
        return create_default_detail_view_controller(
            log_presenter=base.log_presenter,
            table_presenter=base.table_presenter,
        )

    def create_table_view(
        self,
        *,
        base: TuiBaseDependencies,
        table_renderer: DataTableRenderer,
    ):
        return create_default_table_view_controller(
            db=base.db,
            log_state=base.log_state,
            table_renderer=table_renderer,
        )

    def create_log_view(
        self,
        *,
        base: TuiBaseDependencies,
        table_renderer: DataTableRenderer,
        scroll_controller: DataTableScrollController,
        log_bus: Any,
        detail_updater: Callable[[int | None], None],
        rows_updater: Callable[[list[dict[str, Any]]], None],
        call_after_refresh: Callable[..., Any],
    ) -> TuiLogViewController:
        return TuiLogViewController(
            log_presenter=base.log_presenter,
            log_state=base.log_state,
            table_renderer=table_renderer,
            scroll_controller=scroll_controller,
            log_bus=log_bus,
            detail_updater=detail_updater,
            rows_updater=rows_updater,
            call_after_refresh=call_after_refresh,
        )

    def create_lifecycle(self) -> TuiLifecycleController:
        return TuiLifecycleController()
