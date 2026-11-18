from __future__ import annotations

import sqlite3
import threading
from pathlib import Path


class SQLiteConnectionFactory:
    """SQLite 连接工厂。"""

    @staticmethod
    def connect(database_path: str | Path) -> sqlite3.Connection:
        path = Path(database_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA synchronous=NORMAL")
        return conn


class SQLiteSchemaInitializer:
    """SQLite Schema 初始化器。"""

    SCHEMA_SQL = """
    CREATE TABLE IF NOT EXISTS meta (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS kv_store (
        namespace TEXT NOT NULL,
        key TEXT NOT NULL,
        value BLOB NOT NULL,
        updated_at REAL NOT NULL,
        PRIMARY KEY(namespace, key)
    );

    CREATE TABLE IF NOT EXISTS permission_subjects (
        kind TEXT NOT NULL,
        subject_id TEXT NOT NULL,
        created_at REAL NOT NULL,
        PRIMARY KEY(kind, subject_id)
    );

    CREATE TABLE IF NOT EXISTS feature_items (
        namespace TEXT NOT NULL,
        item TEXT NOT NULL,
        value BLOB,
        created_at REAL NOT NULL,
        updated_at REAL NOT NULL,
        PRIMARY KEY(namespace, item)
    );

    CREATE TABLE IF NOT EXISTS group_notice_blacklist (
        group_id TEXT PRIMARY KEY,
        reason TEXT NOT NULL DEFAULT '',
        created_at REAL NOT NULL,
        updated_at REAL NOT NULL
    );

    CREATE TABLE IF NOT EXISTS usage_counters (
        namespace TEXT NOT NULL,
        subject_id TEXT NOT NULL,
        count INTEGER NOT NULL DEFAULT 0,
        updated_at REAL NOT NULL,
        PRIMARY KEY(namespace, subject_id)
    );

    CREATE TABLE IF NOT EXISTS auto_apply_refusals (
        user_id TEXT PRIMARY KEY,
        times INTEGER NOT NULL,
        last_time REAL NOT NULL
    );

    CREATE TABLE IF NOT EXISTS ai_sessions (
        user_id TEXT PRIMARY KEY,
        cnt INTEGER NOT NULL DEFAULT 0,
        sent INTEGER NOT NULL DEFAULT 0,
        received INTEGER NOT NULL DEFAULT 0,
        messages BLOB NOT NULL,
        updated_at REAL NOT NULL
    );

    CREATE TABLE IF NOT EXISTS ai_runs (
        run_id TEXT PRIMARY KEY,
        source_key TEXT NOT NULL UNIQUE,
        user_id TEXT NOT NULL,
        provider TEXT NOT NULL,
        source TEXT NOT NULL,
        status TEXT NOT NULL,
        result TEXT NOT NULL DEFAULT '',
        reply_ids TEXT NOT NULL DEFAULT '[]',
        send_status TEXT NOT NULL DEFAULT 'pending',
        error_code TEXT NOT NULL DEFAULT '',
        usage TEXT NOT NULL DEFAULT '{}',
        checkpoint TEXT NOT NULL DEFAULT '{}',
        delivery TEXT NOT NULL DEFAULT '{}',
        created_at REAL NOT NULL,
        updated_at REAL NOT NULL,
        expires_at REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ai_runs_user_time ON ai_runs(user_id, created_at);
    CREATE INDEX IF NOT EXISTS ai_runs_expiry ON ai_runs(expires_at);

    CREATE TABLE IF NOT EXISTS ai_images (
        image_id TEXT PRIMARY KEY,
        user_id TEXT NOT NULL,
        source TEXT NOT NULL,
        cache_path TEXT NOT NULL,
        media_type TEXT NOT NULL,
        checksum TEXT NOT NULL,
        processing_version TEXT NOT NULL,
        byte_size INTEGER NOT NULL,
        width INTEGER NOT NULL,
        height INTEGER NOT NULL,
        status TEXT NOT NULL DEFAULT 'ready',
        run_id TEXT REFERENCES ai_runs(run_id) ON DELETE SET NULL,
        created_at REAL NOT NULL,
        updated_at REAL NOT NULL,
        expires_at REAL NOT NULL,
        UNIQUE(user_id, checksum, processing_version)
    );
    CREATE INDEX IF NOT EXISTS ai_images_expiry ON ai_images(expires_at);

    CREATE TABLE IF NOT EXISTS ai_image_uses (
        image_id TEXT NOT NULL REFERENCES ai_images(image_id) ON DELETE CASCADE,
        run_id TEXT NOT NULL REFERENCES ai_runs(run_id) ON DELETE CASCADE,
        PRIMARY KEY(image_id, run_id)
    );

    CREATE TABLE IF NOT EXISTS ai_image_operations (
        operation_id TEXT PRIMARY KEY,
        request_key TEXT NOT NULL UNIQUE,
        user_id TEXT NOT NULL,
        signature TEXT NOT NULL,
        run_id TEXT REFERENCES ai_runs(run_id) ON DELETE SET NULL,
        worker_token TEXT NOT NULL,
        status TEXT NOT NULL,
        input_ids TEXT NOT NULL DEFAULT '[]',
        image_ids TEXT NOT NULL DEFAULT '[]',
        charged INTEGER NOT NULL DEFAULT 0,
        send_status TEXT NOT NULL DEFAULT 'pending',
        delivery TEXT NOT NULL DEFAULT '{}',
        error_code TEXT NOT NULL DEFAULT '',
        created_at REAL NOT NULL,
        updated_at REAL NOT NULL,
        expires_at REAL NOT NULL
    );
    CREATE INDEX IF NOT EXISTS ai_image_operations_user
        ON ai_image_operations(user_id, signature, created_at);
    CREATE INDEX IF NOT EXISTS ai_image_operations_status ON ai_image_operations(status);

    CREATE TABLE IF NOT EXISTS message_stats (
        group_id TEXT NOT NULL,
        date TEXT NOT NULL,
        user_id TEXT NOT NULL,
        nickname TEXT NOT NULL,
        message_count INTEGER NOT NULL DEFAULT 0,
        updated_at REAL NOT NULL,
        PRIMARY KEY(group_id, date, user_id)
    );

    CREATE TABLE IF NOT EXISTS scheduled_state (
        key TEXT PRIMARY KEY,
        value BLOB NOT NULL,
        updated_at REAL NOT NULL
    );

    CREATE TABLE IF NOT EXISTS plugin_state (
        name TEXT PRIMARY KEY,
        enabled INTEGER NOT NULL DEFAULT 1,
        reload_requested INTEGER NOT NULL DEFAULT 0,
        last_status TEXT NOT NULL DEFAULT 'unknown',
        last_error TEXT NOT NULL DEFAULT '',
        updated_at REAL NOT NULL
    );

    CREATE TABLE IF NOT EXISTS plugin_feature_state (
        plugin_name TEXT NOT NULL,
        feature_name TEXT NOT NULL,
        enabled INTEGER NOT NULL DEFAULT 1,
        reload_requested INTEGER NOT NULL DEFAULT 0,
        last_status TEXT NOT NULL DEFAULT 'unknown',
        last_error TEXT NOT NULL DEFAULT '',
        updated_at REAL NOT NULL,
        PRIMARY KEY(plugin_name, feature_name)
    );
    """

    @classmethod
    def init_schema(cls, conn: sqlite3.Connection, lock: threading.RLock) -> None:
        with lock, conn:
            conn.executescript(cls.SCHEMA_SQL)
            columns = {row[1] for row in conn.execute("PRAGMA table_info(ai_runs)")}
            for name in ("usage", "checkpoint", "delivery"):
                if name not in columns:
                    conn.execute(f"ALTER TABLE ai_runs ADD COLUMN {name} TEXT NOT NULL DEFAULT '{{}}'")
