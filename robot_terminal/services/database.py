from __future__ import annotations

from pathlib import Path
from typing import Any

from robot_core.foundation.paths import PLUGIN_DIR
from robot_core.persistence.storage import SQLiteStorage, get_storage
from robot_terminal.services.plugin_metadata import PluginMetadataScanner
from robot_terminal.services.table_service import TerminalTableService


class DbManager:
    """终端数据库管理门面。

    `RobotTui` 继续只依赖这个类，具体职责已经拆到：
    - `PluginMetadataScanner`：插件与小功能元数据扫描。
    - `TerminalTableService`：业务表查询、插件状态操作和删除动作。
    """

    def __init__(self, storage: SQLiteStorage | None = None, *, plugin_dir: Path = PLUGIN_DIR) -> None:
        self.storage = storage if storage is not None else get_storage()
        self.metadata_scanner = PluginMetadataScanner(plugin_dir)
        self.table_service = TerminalTableService(self.storage, self.metadata_scanner)

    @property
    def conn(self):
        return self.table_service.conn

    def current_plugin_names(self) -> list[str]:
        return self.metadata_scanner.current_plugin_names()

    def current_plugin_metadata(self) -> dict[str, dict[str, str]]:
        return self.metadata_scanner.current_plugin_metadata()

    def current_plugin_feature_metadata(self) -> dict[tuple[str, str], dict[str, str]]:
        return self.metadata_scanner.current_plugin_feature_metadata()

    def ensure_business_table(self, table: str) -> None:
        self.table_service.ensure_business_table(table)

    def list_rows(self, table: str, limit: int = 100) -> list[dict[str, Any]]:
        return self.table_service.list_rows(table, limit)

    def ensure_plugin_state_for_files(self) -> None:
        self.table_service.ensure_plugin_state_for_files()

    def ensure_plugin_feature_state_for_files(self) -> None:
        self.table_service.ensure_plugin_feature_state_for_files()

    def plugin_enable(self, name: str, enabled: bool) -> None:
        self.table_service.plugin_enable(name, enabled)

    def plugin_reload(self, name: str) -> None:
        self.table_service.plugin_reload(name)

    def plugin_clear_reload(self, name: str) -> None:
        self.table_service.plugin_clear_reload(name)

    def plugin_feature_enable(self, plugin_name: str, feature_name: str, enabled: bool) -> None:
        self.table_service.plugin_feature_enable(plugin_name, feature_name, enabled)

    def plugin_feature_reload(self, plugin_name: str, feature_name: str) -> None:
        self.table_service.plugin_feature_reload(plugin_name, feature_name)

    def plugin_feature_clear_reload(self, plugin_name: str, feature_name: str) -> None:
        self.table_service.plugin_feature_clear_reload(plugin_name, feature_name)

    def permission_del(self, kind: str, subject_id: str) -> None:
        self.table_service.permission_del(kind, subject_id)

    def feature_del(self, namespace: str, item: str) -> None:
        self.table_service.feature_del(namespace, item)

    def counter_del(self, namespace: str, subject_id: str) -> None:
        self.table_service.counter_del(namespace, subject_id)

    def refusal_del(self, user_id: str) -> None:
        self.table_service.refusal_del(user_id)

    def ai_del(self, user_id: str) -> None:
        self.table_service.ai_del(user_id)

    def editable_fields(self, table: str) -> list[str]:
        return self.table_service.editable_fields(table)

    def form_defaults(self, table: str) -> dict[str, str]:
        return self.table_service.form_defaults(table)

    def form_values(self, table: str, row: dict[str, Any]) -> dict[str, str]:
        return self.table_service.form_values(table, row)

    def insert_row(self, table: str, values: dict[str, str]) -> bool:
        return self.table_service.insert_row(table, values)

    def update_row(self, table: str, row: dict[str, Any], values: dict[str, str]) -> bool:
        return self.table_service.update_row(table, row, values)

    def delete_row(self, table: str, row: dict[str, Any]) -> bool:
        return self.table_service.delete_row(table, row)
