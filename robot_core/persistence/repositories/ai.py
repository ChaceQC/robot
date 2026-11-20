from __future__ import annotations

import json
from typing import Any

from robot_core.persistence.repositories.base import SQLiteRepository


class AutoApplyRepository(SQLiteRepository):
    def get_refusal(self, user_id: str) -> dict[str, float | int] | None:
        row = self.conn.execute(
            "SELECT times, last_time FROM auto_apply_refusals WHERE user_id=?",
            (str(user_id),),
        ).fetchone()
        return {"times": int(row["times"]), "time": float(row["last_time"])} if row else None

    def set_refusal(self, user_id: str, times: int, last_time: float | None = None) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                """
                INSERT INTO auto_apply_refusals(user_id, times, last_time)
                VALUES(?, ?, ?)
                ON CONFLICT(user_id) DO UPDATE SET times=excluded.times, last_time=excluded.last_time
                """,
                (str(user_id), int(times), float(last_time or self.now())),
            )

    def delete_refusal(self, user_id: str) -> None:
        with self.lock, self.conn:
            self.conn.execute("DELETE FROM auto_apply_refusals WHERE user_id=?", (str(user_id),))

    def all_refusals(self) -> dict[str, dict[str, float | int]]:
        rows = self.conn.execute("SELECT user_id, times, last_time FROM auto_apply_refusals").fetchall()
        return {
            str(row["user_id"]): {"times": int(row["times"]), "time": float(row["last_time"])}
            for row in rows
        }


class AiSessionRepository(SQLiteRepository):
    def load_all(self) -> dict[str, dict[str, Any]]:
        rows = self.conn.execute("SELECT user_id, cnt, sent, received, messages FROM ai_sessions").fetchall()
        return {
            str(row["user_id"]): {
                "cnt": int(row["cnt"]),
                "send": int(row["sent"]),
                "get": int(row["received"]),
                "messages": self.loads(row["messages"], []),
            }
            for row in rows
        }

    def get_count(self, user_id: str) -> int:
        with self.lock:
            row = self.conn.execute(
                "SELECT cnt FROM ai_sessions WHERE user_id=?", (str(user_id),),
            ).fetchone()
        return int(row["cnt"]) if row else 0

    def reset_count(self, user_id: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "UPDATE ai_sessions SET cnt=0, updated_at=? WHERE user_id=?",
                (self.now(), str(user_id)),
            )

    def save(self, user_id: str, session: dict[str, Any], *, count_delta: int | None = None) -> None:
        """None 写入会话带来的绝对轮次；0 保留当前值，其余按增量更新。"""
        with self.lock, self.conn:
            self._write(user_id, session, count_delta=count_delta)

    def _write(self, user_id: str, session: dict[str, Any], *, count_delta: int | None = None) -> None:
        count_update = ""
        if count_delta is None:
            count_update = "cnt=excluded.cnt,"
        elif count_delta:
            count_update = "cnt=ai_sessions.cnt + excluded.cnt,"
        self.conn.execute(
            f"""
            INSERT INTO ai_sessions(user_id, cnt, sent, received, messages, updated_at)
            VALUES(?, ?, ?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET {count_update}
                sent=excluded.sent, received=excluded.received,
                messages=excluded.messages, updated_at=excluded.updated_at
            """,
            (str(user_id), int(session.get("cnt", 0)) if count_delta is None else count_delta,
             int(session.get("send", session.get("sent", 0))),
             int(session.get("get", session.get("received", 0))),
             self.dumps(session.get("messages", [])), self.now()),
        )

    def settle_run(
        self, user_id: str, session: dict[str, Any], run_id: str, *,
        status: str, result: str, error_code: str, checkpoint: dict[str, Any],
        send_status: str = "pending", count_delta: int = 0,
    ) -> bool:
        """会话、计数和运行结果在同一事务结算；重入和已取消运行不能再次结算。"""
        with self.lock, self.conn:
            changed = self.conn.execute(
                """UPDATE ai_runs SET status=?, result=?, error_code=?, checkpoint=?,
                   send_status=?, updated_at=? WHERE run_id=? AND user_id=?
                   AND status IN ('running', 'waiting_tool')""",
                (status, result, error_code, json.dumps(checkpoint, ensure_ascii=False, separators=(",", ":")),
                 send_status, self.now(), run_id, str(user_id)),
            )
            if changed.rowcount != 1:
                return False
            self._write(user_id, session, count_delta=count_delta)
            return True

    def save_all(self, sessions: dict[str, dict[str, Any]]) -> None:
        for user_id, session in sessions.items():
            self.save(user_id, session)
