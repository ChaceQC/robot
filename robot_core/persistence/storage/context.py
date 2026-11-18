from __future__ import annotations

import threading
from pathlib import Path
from typing import Any

from robot_core.configuration.config import Config
from robot_core.foundation.paths import ensure_runtime_dirs
from robot_core.persistence.schema import SQLiteConnectionFactory, SQLiteSchemaInitializer
from robot_core.persistence.storage.repositories import SQLiteStorageRepositories
from robot_core.persistence.storage.serialization import SQLiteStorageSerializer


class SQLiteStorageContext:
    """SQLiteStorage 连接上下文。"""

    def __init__(self, database_path: str | Path | None = None) -> None:
        ensure_runtime_dirs()
        if database_path is None:
            database_path = Config().database_path
        self.database_path = Path(database_path)
        self._lock = threading.RLock()
        self._permission_cache: dict[str, frozenset[str]] = {}
        self._conn = SQLiteConnectionFactory.connect(self.database_path)
        self.init_schema()
        self.repositories = SQLiteStorageRepositories.create(self._conn, self._lock, self.dumps, self.loads)

    @staticmethod
    def dumps(value: Any) -> bytes:
        return SQLiteStorageSerializer.dumps(value)

    @staticmethod
    def loads(value: bytes | memoryview | None, default: Any = None) -> Any:
        return SQLiteStorageSerializer.loads(value, default)

    def init_schema(self) -> None:
        SQLiteSchemaInitializer.init_schema(self._conn, self._lock)

    def close(self) -> None:
        with self._lock:
            self._conn.close()
