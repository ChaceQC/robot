from __future__ import annotations

from typing import Any, Iterable


class AccessStorageMixin:
    """权限、功能项和计数器 Facade。"""

    PERMISSION_KINDS = (
        "admin",
        "black_user",
        "black_group",
        "white_user",
        "white_group",
    )

    def permissions(self, kind: str) -> set[str]:
        kind = str(kind)
        with self._lock:
            cached = self._permission_cache.get(kind)
            if cached is None:
                cached = frozenset(self.repositories.permission.list(kind))
                self._permission_cache[kind] = cached
            return set(cached)

    def preload_permissions(self) -> None:
        for kind in self.PERMISSION_KINDS:
            self.permissions(kind)

    def invalidate_permissions(self, kind: str | None = None) -> None:
        with self._lock:
            if kind is None:
                self._permission_cache.clear()
            else:
                self._permission_cache.pop(str(kind), None)

    def refresh_permissions(self) -> None:
        self.invalidate_permissions()
        self.preload_permissions()

    def add_permission(self, kind: str, subject_id: str) -> None:
        self.repositories.permission.add(kind, subject_id)
        self.invalidate_permissions(kind)

    def remove_permission(self, kind: str, subject_id: str) -> None:
        self.repositories.permission.remove(kind, subject_id)
        self.invalidate_permissions(kind)

    def set_permissions(self, kind: str, subject_ids: Iterable[str]) -> None:
        self.repositories.permission.replace(kind, subject_ids)
        self.invalidate_permissions(kind)

    def feature_items(self, namespace: str) -> list[str]:
        return self.repositories.feature.items(namespace)

    def feature_map(self, namespace: str) -> dict[str, Any]:
        return self.repositories.feature.map(namespace)

    def get_feature_value(self, namespace: str, item: str, default: Any = None) -> Any:
        return self.repositories.feature.get(namespace, item, default)

    def set_feature_item(self, namespace: str, item: str, value: Any = True) -> None:
        self.repositories.feature.set(namespace, item, value)

    def delete_feature_item(self, namespace: str, item: str) -> None:
        self.repositories.feature.delete(namespace, item)

    def group_notice_black_groups(self) -> set[str]:
        return self.repositories.group_notice.black_groups()

    def group_notice_blacklist_rows(self) -> list[dict[str, Any]]:
        return self.repositories.group_notice.blacklist_rows()

    def add_group_notice_black_group(self, group_id: str, reason: str = "") -> None:
        self.repositories.group_notice.add_black_group(group_id, reason)

    def remove_group_notice_black_group(self, group_id: str) -> None:
        self.repositories.group_notice.remove_black_group(group_id)

    def get_counter(self, namespace: str, subject_id: str, default: int = 0) -> int:
        return self.repositories.counter.get(namespace, subject_id, default)

    def set_counter(self, namespace: str, subject_id: str, count: int) -> None:
        self.repositories.counter.set(namespace, subject_id, count)

    def counters(self, namespace: str) -> dict[str, int]:
        return self.repositories.counter.map(namespace)
