from __future__ import annotations

import sqlite3
from typing import Any

from robot_core.persistence.storage import SQLiteStorage, get_storage
from robot_terminal.services.plugin_metadata import PluginMetadataScanner
from robot_terminal.services.table_service.actions import TerminalTableActionService
from robot_terminal.services.table_service.crud import TerminalTableCrudService
from robot_terminal.services.table_service.plugin_state import TerminalPluginStateTableService
from robot_terminal.services.table_service.queries import TerminalTableQueryService
from robot_terminal.services.table_service.schema import TerminalTableSchemaGuard


class TerminalTableService:
    """终端 TUI 使用的 SQLite 业务表服务 Facade。"""

    def __init__(
        self,
        storage: SQLiteStorage | None = None,
        metadata_scanner: PluginMetadataScanner | None = None,
    ) -> None:
        self.storage = storage or get_storage()
        self.conn = self.storage._conn
        self.conn.row_factory = sqlite3.Row
        self.metadata_scanner = metadata_scanner or PluginMetadataScanner()
        self.schema = TerminalTableSchemaGuard()
        self.plugin_tables = TerminalPluginStateTableService(
            storage=self.storage,
            conn=self.conn,
            metadata_scanner=self.metadata_scanner,
        )
        self.queries = TerminalTableQueryService(
            conn=self.conn,
            schema=self.schema,
            plugin_tables=self.plugin_tables,
        )
        self.actions = TerminalTableActionService(storage=self.storage, conn=self.conn)
        self.crud = TerminalTableCrudService(storage=self.storage, schema=self.schema)

    def ensure_business_table(self, table: str) -> None:
        self.schema.ensure_business_table(table)

    def list_rows(self, table: str, limit: int = 100) -> list[dict[str, Any]]:
        return self.queries.list_rows(table, limit)

    def ensure_plugin_state_for_files(self) -> None:
        self.plugin_tables.ensure_plugin_state_for_files()

    def ensure_plugin_feature_state_for_files(self) -> None:
        self.plugin_tables.ensure_plugin_feature_state_for_files()

    def plugin_enable(self, name: str, enabled: bool) -> None:
        self.actions.plugin_enable(name, enabled)

    def plugin_reload(self, name: str) -> None:
        self.actions.plugin_reload(name)

    def plugin_clear_reload(self, name: str) -> None:
        self.actions.plugin_clear_reload(name)

    def plugin_feature_enable(self, plugin_name: str, feature_name: str, enabled: bool) -> None:
        self.actions.plugin_feature_enable(plugin_name, feature_name, enabled)

    def plugin_feature_reload(self, plugin_name: str, feature_name: str) -> None:
        self.actions.plugin_feature_reload(plugin_name, feature_name)

    def plugin_feature_clear_reload(self, plugin_name: str, feature_name: str) -> None:
        self.actions.plugin_feature_clear_reload(plugin_name, feature_name)

    def permission_del(self, kind: str, subject_id: str) -> None:
        self.actions.permission_del(kind, subject_id)

    def feature_del(self, namespace: str, item: str) -> None:
        self.actions.feature_del(namespace, item)

    def counter_del(self, namespace: str, subject_id: str) -> None:
        self.actions.counter_del(namespace, subject_id)

    def refusal_del(self, user_id: str) -> None:
        self.actions.refusal_del(user_id)

    def ai_del(self, user_id: str) -> None:
        self.actions.ai_del(user_id)

    def schedule_clear(self) -> None:
        self.actions.schedule_clear()

    def editable_fields(self, table: str) -> list[str]:
        return self.crud.editable_fields(table)

    def form_defaults(self, table: str) -> dict[str, str]:
        return self.crud.form_defaults(table)

    def form_values(self, table: str, row: dict[str, Any]) -> dict[str, str]:
        return self.crud.form_values(table, row)

    def insert_row(self, table: str, values: dict[str, str]) -> bool:
        return self.crud.insert_row(table, values)

    def update_row(self, table: str, row: dict[str, Any], values: dict[str, str]) -> bool:
        return self.crud.update_row(table, row, values)

    def delete_row(self, table: str, row: dict[str, Any]) -> bool:
        return self.crud.delete_row(table, row)
