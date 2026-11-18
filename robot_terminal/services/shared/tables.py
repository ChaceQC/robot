from __future__ import annotations


BUSINESS_TABLES = [
    "permission_subjects",
    "feature_items",
    "group_notice_blacklist",
    "usage_counters",
    "auto_apply_refusals",
    "ai_sessions",
    "scheduled_state",
    "plugin_state",
    "plugin_features",
    "kv_store",
    "meta",
]

EXCLUDED_TABLES = {
    "message_stats",
    "sqlite_sequence",
}

TABLE_COLUMNS: dict[str, list[str]] = {
    "permission_subjects": ["kind", "subject_id", "created_at"],
    "feature_items": ["namespace", "item", "value", "updated_at"],
    "group_notice_blacklist": ["group_id", "reason", "created_at", "updated_at"],
    "usage_counters": ["namespace", "subject_id", "count", "updated_at"],
    "auto_apply_refusals": ["user_id", "times", "last_time"],
    "ai_sessions": ["user_id", "cnt", "sent", "received", "bytes", "updated_at"],
    "scheduled_state": ["key", "bytes", "updated_at"],
    "plugin_state": [
        "name",
        "display_name",
        "description",
        "enabled",
        "reload_requested",
        "last_status",
        "last_error",
        "updated_at",
    ],
    "plugin_features": [
        "plugin_name",
        "feature_name",
        "display_name",
        "description",
        "trigger",
        "cmd_type",
        "permission",
        "enabled",
        "reload_requested",
        "last_status",
        "last_error",
        "updated_at",
    ],
    "kv_store": ["namespace", "key", "value", "updated_at"],
    "meta": ["key", "value"],
}
