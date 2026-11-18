from __future__ import annotations

from typing import Any

from robot_core.persistence.repositories.base import SQLiteRepository


class GroupNoticeRepository(SQLiteRepository):
    """入退群提示插件存储。"""

    def black_groups(self) -> set[str]:
        rows = self.conn.execute(
            "SELECT group_id FROM group_notice_blacklist ORDER BY group_id",
        ).fetchall()
        return {str(row["group_id"]) for row in rows}

    def blacklist_rows(self) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            """
            SELECT group_id, reason, created_at, updated_at
            FROM group_notice_blacklist
            ORDER BY group_id
            """,
        ).fetchall()
        return [dict(row) for row in rows]

    def add_black_group(self, group_id: str, reason: str = "") -> None:
        now = self.now()
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO group_notice_blacklist(group_id, reason, created_at, updated_at)
                VALUES(?, ?, ?, ?)
                ON CONFLICT(group_id) DO UPDATE SET reason=excluded.reason, updated_at=excluded.updated_at
                """,
                (str(group_id), str(reason or ""), now, now),
            )

    def remove_black_group(self, group_id: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "DELETE FROM group_notice_blacklist WHERE group_id=?",
                (str(group_id),),
            )
