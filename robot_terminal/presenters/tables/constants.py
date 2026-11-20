from __future__ import annotations


TABLE_ORDER = [
    "plugin_state",
    "plugin_features",
    "permission_subjects",
    "feature_items",
    "group_notice_blacklist",
    "usage_counters",
    "auto_apply_refusals",
    "ai_sessions",
    "scheduled_state",
    "kv_store",
    "meta",
]

PLUGIN_TABLES = {"plugin_state", "plugin_features"}

PLUGIN_STATUS_LABELS = {
    "enabled": "配置启用",
    "reload_requested": "重载请求",
    "last_status": "最近运行结果",
    "last_error": "最近运行错误",
}
