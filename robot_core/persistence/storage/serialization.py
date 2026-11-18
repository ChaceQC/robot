from __future__ import annotations

import pickle
from typing import Any


class SQLiteStorageSerializer:
    """SQLiteStorage BLOB 序列化策略。"""

    @staticmethod
    def dumps(value: Any) -> bytes:
        return pickle.dumps(value, protocol=pickle.HIGHEST_PROTOCOL)

    @staticmethod
    def loads(value: bytes | memoryview | None, default: Any = None) -> Any:
        if value is None:
            return default
        return pickle.loads(bytes(value))
