from __future__ import annotations

import threading

from robot_core.persistence.storage.facade import SQLiteStorage


_storage: SQLiteStorage | None = None
_storage_lock = threading.Lock()


def get_storage() -> SQLiteStorage:
    global _storage
    if _storage is None:
        with _storage_lock:
            if _storage is None:
                _storage = SQLiteStorage()
    return _storage
