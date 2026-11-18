from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from typing import Any

from robot_core.persistence.storage import SQLiteStorage
from robot_terminal.services.shared import BUSINESS_TABLES
from robot_terminal.services.table_service.schema import TerminalTableSchemaGuard


@dataclass(frozen=True, slots=True)
class CrudTableSpec:
    """TUI 可编辑业务表定义。"""

    storage_table: str
    primary_keys: tuple[str, ...]
    editable_fields: tuple[str, ...]
    int_fields: frozenset[str] = field(default_factory=frozenset)
    float_fields: frozenset[str] = field(default_factory=frozenset)
    blob_fields: frozenset[str] = field(default_factory=frozenset)
    insert_now_fields: tuple[str, ...] = ()
    update_now_fields: tuple[str, ...] = ()
    defaults: dict[str, Any] = field(default_factory=dict)


CRUD_TABLES: dict[str, CrudTableSpec] = {
    "permission_subjects": CrudTableSpec(
        storage_table="permission_subjects",
        primary_keys=("kind", "subject_id"),
        editable_fields=("kind", "subject_id"),
        insert_now_fields=("created_at",),
    ),
    "feature_items": CrudTableSpec(
        storage_table="feature_items",
        primary_keys=("namespace", "item"),
        editable_fields=("namespace", "item", "value"),
        blob_fields=frozenset({"value"}),
        insert_now_fields=("created_at", "updated_at"),
        update_now_fields=("updated_at",),
        defaults={"value": "true"},
    ),
    "group_notice_blacklist": CrudTableSpec(
        storage_table="group_notice_blacklist",
        primary_keys=("group_id",),
        editable_fields=("group_id", "reason"),
        insert_now_fields=("created_at",),
        update_now_fields=("updated_at",),
        defaults={"reason": ""},
    ),
    "usage_counters": CrudTableSpec(
        storage_table="usage_counters",
        primary_keys=("namespace", "subject_id"),
        editable_fields=("namespace", "subject_id", "count"),
        int_fields=frozenset({"count"}),
        update_now_fields=("updated_at",),
        defaults={"count": "0"},
    ),
    "auto_apply_refusals": CrudTableSpec(
        storage_table="auto_apply_refusals",
        primary_keys=("user_id",),
        editable_fields=("user_id", "times", "last_time"),
        int_fields=frozenset({"times"}),
        float_fields=frozenset({"last_time"}),
        defaults={"times": "0", "last_time": "0"},
    ),
    "ai_sessions": CrudTableSpec(
        storage_table="ai_sessions",
        primary_keys=("user_id",),
        editable_fields=("user_id", "cnt", "sent", "received", "messages"),
        int_fields=frozenset({"cnt", "sent", "received"}),
        blob_fields=frozenset({"messages"}),
        update_now_fields=("updated_at",),
        defaults={"cnt": "0", "sent": "0", "received": "0", "messages": "[]"},
    ),
    "scheduled_state": CrudTableSpec(
        storage_table="scheduled_state",
        primary_keys=("key",),
        editable_fields=("key", "value"),
        blob_fields=frozenset({"value"}),
        update_now_fields=("updated_at",),
        defaults={"key": "tasks", "value": "[]"},
    ),
    "plugin_state": CrudTableSpec(
        storage_table="plugin_state",
        primary_keys=("name",),
        editable_fields=("name", "enabled", "reload_requested", "last_status", "last_error"),
        int_fields=frozenset({"enabled", "reload_requested"}),
        update_now_fields=("updated_at",),
        defaults={"enabled": "1", "reload_requested": "0", "last_status": "unknown", "last_error": ""},
    ),
    "plugin_features": CrudTableSpec(
        storage_table="plugin_feature_state",
        primary_keys=("plugin_name", "feature_name"),
        editable_fields=("plugin_name", "feature_name", "enabled", "reload_requested", "last_status", "last_error"),
        int_fields=frozenset({"enabled", "reload_requested"}),
        update_now_fields=("updated_at",),
        defaults={"enabled": "1", "reload_requested": "0", "last_status": "unknown", "last_error": ""},
    ),
    "kv_store": CrudTableSpec(
        storage_table="kv_store",
        primary_keys=("namespace", "key"),
        editable_fields=("namespace", "key", "value"),
        blob_fields=frozenset({"value"}),
        update_now_fields=("updated_at",),
        defaults={"value": "null"},
    ),
    "meta": CrudTableSpec(
        storage_table="meta",
        primary_keys=("key",),
        editable_fields=("key", "value"),
    ),
}


class TerminalTableCrudService:
    """TUI 业务表新增、编辑、删除服务。"""

    def __init__(
        self,
        *,
        storage: SQLiteStorage,
        schema: TerminalTableSchemaGuard,
    ) -> None:
        self.storage = storage
        self.conn = storage._conn
        self.schema = schema

    def editable_fields(self, table_name: str) -> list[str]:
        return list(self._spec(table_name).editable_fields)

    def form_defaults(self, table_name: str) -> dict[str, str]:
        spec = self._spec(table_name)
        return {field: str(spec.defaults.get(field, "")) for field in spec.editable_fields}

    def form_values(self, table_name: str, row: dict[str, Any]) -> dict[str, str]:
        spec = self._spec(table_name)
        full_row = self._load_storage_row(table_name, row) or row
        return {
            field: self._format_form_value(spec, field, full_row.get(field, spec.defaults.get(field, "")))
            for field in spec.editable_fields
        }

    def insert_row(self, table_name: str, values: dict[str, str]) -> bool:
        spec = self._spec(table_name)
        payload = self._parse_payload(spec, values)
        now = time.time()
        for field_name in spec.insert_now_fields:
            payload[field_name] = now
        for field_name in spec.update_now_fields:
            payload[field_name] = now

        columns = list(payload.keys())
        placeholders = ", ".join("?" for _ in columns)
        quoted_columns = ", ".join(self._quote(column) for column in columns)
        update_columns = [column for column in columns if column not in spec.primary_keys and column not in spec.insert_now_fields]
        conflict = ", ".join(self._quote(column) for column in spec.primary_keys)
        if update_columns:
            update_clause = ", ".join(f"{self._quote(column)}=excluded.{self._quote(column)}" for column in update_columns)
            sql = (
                f"INSERT INTO {self._quote(spec.storage_table)}({quoted_columns}) VALUES({placeholders}) "
                f"ON CONFLICT({conflict}) DO UPDATE SET {update_clause}"
            )
        else:
            sql = (
                f"INSERT OR IGNORE INTO {self._quote(spec.storage_table)}({quoted_columns}) "
                f"VALUES({placeholders})"
            )

        with self.conn:
            self.conn.execute(sql, tuple(payload[column] for column in columns))
        self._refresh_permission_cache(spec)
        return True

    def update_row(self, table_name: str, row: dict[str, Any], values: dict[str, str]) -> bool:
        spec = self._spec(table_name)
        payload = self._parse_payload(spec, values)
        for field_name in spec.update_now_fields:
            payload[field_name] = time.time()

        old_key = self._primary_key_values(spec, row)
        assignments = ", ".join(f"{self._quote(column)}=?" for column in payload)
        where = " AND ".join(f"{self._quote(column)}=?" for column in spec.primary_keys)
        params = (*payload.values(), *old_key)
        with self.conn:
            cur = self.conn.execute(
                f"UPDATE {self._quote(spec.storage_table)} SET {assignments} WHERE {where}",
                params,
            )
        if cur.rowcount > 0:
            self._refresh_permission_cache(spec)
        return cur.rowcount > 0

    def delete_row(self, table_name: str, row: dict[str, Any]) -> bool:
        spec = self._spec(table_name)
        key_values = self._primary_key_values(spec, row)
        where = " AND ".join(f"{self._quote(column)}=?" for column in spec.primary_keys)
        with self.conn:
            cur = self.conn.execute(
                f"DELETE FROM {self._quote(spec.storage_table)} WHERE {where}",
                key_values,
            )
        if cur.rowcount > 0:
            self._refresh_permission_cache(spec)
        return cur.rowcount > 0

    def _refresh_permission_cache(self, spec: CrudTableSpec) -> None:
        if spec.storage_table == "permission_subjects":
            self.storage.refresh_permissions()

    def _spec(self, table_name: str) -> CrudTableSpec:
        self.schema.ensure_business_table(table_name)
        spec = CRUD_TABLES.get(table_name)
        if spec is None:
            raise ValueError(f"{table_name} 暂不支持 TUI 增删改")
        return spec

    def _load_storage_row(self, table_name: str, row: dict[str, Any]) -> dict[str, Any] | None:
        spec = self._spec(table_name)
        key_values = self._primary_key_values(spec, row)
        where = " AND ".join(f"{self._quote(column)}=?" for column in spec.primary_keys)
        db_row = self.conn.execute(
            f"SELECT * FROM {self._quote(spec.storage_table)} WHERE {where}",
            key_values,
        ).fetchone()
        return dict(db_row) if db_row else None

    def _parse_payload(self, spec: CrudTableSpec, values: dict[str, str]) -> dict[str, Any]:
        payload: dict[str, Any] = {}
        for field_name in spec.editable_fields:
            raw_value = values.get(field_name, spec.defaults.get(field_name, ""))
            payload[field_name] = self._parse_field(spec, field_name, raw_value)
        return payload

    def _parse_field(self, spec: CrudTableSpec, field_name: str, raw_value: Any) -> Any:
        text = "" if raw_value is None else str(raw_value)
        if field_name in spec.int_fields:
            return int(text or 0)
        if field_name in spec.float_fields:
            return float(text or 0)
        if field_name in spec.blob_fields:
            return self.storage.dumps(self._parse_jsonish(text))
        return text

    @staticmethod
    def _parse_jsonish(text: str) -> Any:
        stripped = text.strip()
        if not stripped:
            return ""
        try:
            return json.loads(stripped)
        except json.JSONDecodeError:
            return text

    def _format_form_value(self, spec: CrudTableSpec, field_name: str, value: Any) -> str:
        if field_name in spec.blob_fields:
            try:
                decoded = self.storage.loads(value, None)
                return json.dumps(decoded, ensure_ascii=False)
            except Exception:
                return "" if value is None else str(value)
        return "" if value is None else str(value)

    def _primary_key_values(self, spec: CrudTableSpec, row: dict[str, Any]) -> tuple[Any, ...]:
        return tuple(row[key] for key in spec.primary_keys)

    @staticmethod
    def _quote(identifier: str) -> str:
        if identifier not in BUSINESS_TABLES and identifier != "plugin_feature_state":
            if not identifier.replace("_", "").isalnum():
                raise ValueError(f"非法标识符：{identifier}")
        return '"' + identifier.replace('"', '""') + '"'
