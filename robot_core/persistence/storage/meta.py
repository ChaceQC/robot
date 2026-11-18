from __future__ import annotations

from typing import Any


class MetaStorageMixin:
    """meta 与 kv Facade。"""

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        return self.repositories.meta.get(key, default)

    def set_meta(self, key: str, value: str) -> None:
        self.repositories.meta.set(key, value)

    def get_value(self, namespace: str, key: str, default: Any = None) -> Any:
        return self.repositories.kv.get(namespace, key, default)

    def set_value(self, namespace: str, key: str, value: Any) -> None:
        self.repositories.kv.set(namespace, key, value)
