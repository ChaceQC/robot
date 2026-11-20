from __future__ import annotations

import threading

from robot_core.persistence.storage.facade import SQLiteStorage


_storage: SQLiteStorage | None = None
_runtime_storage: SQLiteStorage | None = None
_storage_lock = threading.Lock()


def bind_storage(storage: SQLiteStorage) -> None:
    global _runtime_storage
    _runtime_storage = storage


def unbind_storage(storage: SQLiteStorage) -> None:
    global _runtime_storage
    if _runtime_storage is storage:
        _runtime_storage = None


def get_storage() -> SQLiteStorage:
    global _storage
    if (runtime_storage := _runtime_storage) is not None:
        return runtime_storage
    if _storage is None:
        with _storage_lock:
            if _storage is None:
                _storage = SQLiteStorage()
    return _storage
