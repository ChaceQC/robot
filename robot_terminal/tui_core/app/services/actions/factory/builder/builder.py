from __future__ import annotations

from typing import Any

from robot_terminal.services.database import DbManager
from robot_terminal.tui_core.actions.context import TuiActionContextFactory
from robot_terminal.tui_core.actions.controllers import LogActionController, TableActionController
from robot_terminal.tui_core.actions.coordinator import TuiActionCoordinator
from robot_terminal.tui_core.app.services.actions.models import TuiActionServices
from robot_terminal.tui_core.app.widget_resolver import TuiWidgetResolver, WidgetQuery


class TuiActionServiceBuilder:
    """TUI action 服务装配器。"""

    def build(
        self,
        *,
        db: DbManager,
        log_bus: Any,
        query_one: WidgetQuery,
    ) -> TuiActionServices:
        table_actions = self.create_table_actions(db)
        log_actions = self.create_log_actions(log_bus)
        action_contexts = self.create_action_contexts()
        widget_resolver = self.create_widget_resolver(query_one)
        action_coordinator = self.create_action_coordinator(
            table_actions=table_actions,
            log_actions=log_actions,
        )
        return TuiActionServices(
            table_actions=table_actions,
            log_actions=log_actions,
            action_contexts=action_contexts,
            widget_resolver=widget_resolver,
            action_coordinator=action_coordinator,
        )

    def create_table_actions(self, db: DbManager) -> TableActionController:
        return TableActionController(db)

    def create_log_actions(self, log_bus: Any) -> LogActionController:
        return LogActionController(log_bus)

    def create_action_contexts(self) -> TuiActionContextFactory:
        return TuiActionContextFactory()

    def create_widget_resolver(self, query_one: WidgetQuery) -> TuiWidgetResolver:
        return TuiWidgetResolver(query_one=query_one)

    def create_action_coordinator(
        self,
        *,
        table_actions: TableActionController,
        log_actions: LogActionController,
    ) -> TuiActionCoordinator:
        return TuiActionCoordinator(
            table_actions=table_actions,
            log_actions=log_actions,
        )
