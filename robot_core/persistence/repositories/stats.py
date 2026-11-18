from __future__ import annotations

from typing import Any, Iterable

from robot_core.persistence.repositories.base import SQLiteRepository


class MessageStatsRepository(SQLiteRepository):
    def increment(self, group_id: str, date: str, user_id: str, nickname: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO message_stats(group_id, date, user_id, nickname, message_count, updated_at)
                VALUES(?, ?, ?, ?, 1, ?)
                ON CONFLICT(group_id, date, user_id) DO UPDATE SET
                    nickname=excluded.nickname,
                    message_count=message_stats.message_count + 1,
                    updated_at=excluded.updated_at
                """,
                (str(group_id), date, str(user_id), nickname or str(user_id), self.now()),
            )

    def increment_many(self, rows: Iterable[tuple[str, str, str, str, int]]) -> None:
        items = [
            (
                str(group_id),
                str(date),
                str(user_id),
                nickname or str(user_id),
                max(1, int(message_count)),
                self.now(),
            )
            for group_id, date, user_id, nickname, message_count in rows
        ]
        if not items:
            return
        with self.lock, self.conn:
            self.conn.executemany(
                """
                INSERT INTO message_stats(group_id, date, user_id, nickname, message_count, updated_at)
                VALUES(?, ?, ?, ?, ?, ?)
                ON CONFLICT(group_id, date, user_id) DO UPDATE SET
                    nickname=excluded.nickname,
                    message_count=message_stats.message_count + excluded.message_count,
                    updated_at=excluded.updated_at
                """,
                items,
            )

    def get(self, group_id: str, date: str) -> dict[str, list[Any]]:
        rows = self.conn.execute(
            """
            SELECT user_id, nickname, message_count
            FROM message_stats
            WHERE group_id=? AND date=?
            ORDER BY message_count DESC
            """,
            (str(group_id), date),
        ).fetchall()
        return {str(row["user_id"]): [row["nickname"], int(row["message_count"])] for row in rows}
