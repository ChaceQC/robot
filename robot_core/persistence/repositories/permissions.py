from __future__ import annotations

from typing import Any, Iterable

from robot_core.persistence.repositories.base import SQLiteRepository


class PermissionRepository(SQLiteRepository):
    def list(self, kind: str) -> set[str]:
        rows = self.conn.execute(
            "SELECT subject_id FROM permission_subjects WHERE kind=? ORDER BY subject_id",
            (kind,),
        ).fetchall()
        return {str(row["subject_id"]) for row in rows}

    def add(self, kind: str, subject_id: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "INSERT OR IGNORE INTO permission_subjects(kind, subject_id, created_at) VALUES(?, ?, ?)",
                (kind, str(subject_id), self.now()),
            )

    def remove(self, kind: str, subject_id: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "DELETE FROM permission_subjects WHERE kind=? AND subject_id=?",
                (kind, str(subject_id)),
            )

    def replace(self, kind: str, subject_ids: Iterable[str]) -> None:
        now = self.now()
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM permission_subjects WHERE kind=?", (kind,))
            self.conn.executemany(
                "INSERT OR IGNORE INTO permission_subjects(kind, subject_id, created_at) VALUES(?, ?, ?)",
                [(kind, str(subject_id), now) for subject_id in subject_ids],
            )


class FeatureRepository(SQLiteRepository):
    def items(self, namespace: str) -> list[str]:
        rows = self.conn.execute(
            "SELECT item FROM feature_items WHERE namespace=? ORDER BY item",
            (namespace,),
        ).fetchall()
        return [str(row["item"]) for row in rows]

    def map(self, namespace: str) -> dict[str, Any]:
        rows = self.conn.execute(
            "SELECT item, value FROM feature_items WHERE namespace=? ORDER BY item",
            (namespace,),
        ).fetchall()
        return {str(row["item"]): self.loads(row["value"], None) for row in rows}

    def get(self, namespace: str, item: str, default: Any = None) -> Any:
        row = self.conn.execute(
            "SELECT value FROM feature_items WHERE namespace=? AND item=?",
            (namespace, str(item)),
        ).fetchone()
        return self.loads(row["value"], default) if row else default

    def set(self, namespace: str, item: str, value: Any = True) -> None:
        now = self.now()
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO feature_items(namespace, item, value, created_at, updated_at)
                VALUES(?, ?, ?, ?, ?)
                ON CONFLICT(namespace, item) DO UPDATE SET value=excluded.value, updated_at=excluded.updated_at
                """,
                (namespace, str(item), self.dumps(value), now, now),
            )

    def delete(self, namespace: str, item: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "DELETE FROM feature_items WHERE namespace=? AND item=?",
                (namespace, str(item)),
            )


class CounterRepository(SQLiteRepository):
    def get(self, namespace: str, subject_id: str, default: int = 0) -> int:
        row = self.conn.execute(
            "SELECT count FROM usage_counters WHERE namespace=? AND subject_id=?",
            (namespace, str(subject_id)),
        ).fetchone()
        return int(row["count"]) if row else default

    def set(self, namespace: str, subject_id: str, count: int) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO usage_counters(namespace, subject_id, count, updated_at)
                VALUES(?, ?, ?, ?)
                ON CONFLICT(namespace, subject_id) DO UPDATE SET count=excluded.count, updated_at=excluded.updated_at
                """,
                (namespace, str(subject_id), int(count), self.now()),
            )

    def map(self, namespace: str) -> dict[str, int]:
        rows = self.conn.execute(
            "SELECT subject_id, count FROM usage_counters WHERE namespace=?",
            (namespace,),
        ).fetchall()
        return {str(row["subject_id"]): int(row["count"]) for row in rows}
