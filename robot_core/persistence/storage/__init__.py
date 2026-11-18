from __future__ import annotations

from robot_core.persistence.storage.facade import SQLiteStorage
from robot_core.persistence.storage.singleton import get_storage

__all__ = ["SQLiteStorage", "get_storage"]
