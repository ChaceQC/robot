from __future__ import annotations

import json
from typing import Any

from robot_core.persistence.repositories.base import SQLiteRepository


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class AiRunRepository(SQLiteRepository):
    """来源去重、执行检查点和投递记录；不跨用户读取会话历史。"""

    def create(
        self, run_id: str, source_key: str, user_id: str, provider: str,
        source: dict[str, Any], retention_seconds: float,
    ) -> bool:
        now = self.now()
        with self.lock, self.conn:
            cursor = self.conn.execute(
                """INSERT INTO ai_runs(
                    run_id, source_key, user_id, provider, source, status,
                    created_at, updated_at, expires_at
                ) VALUES(?, ?, ?, ?, ?, 'running', ?, ?, ?)
                ON CONFLICT(source_key) DO NOTHING""",
                (run_id, source_key, str(user_id), provider, _json(source),
                 now, now, now + retention_seconds),
            )
            return cursor.rowcount == 1

    def update(self, run_id: str, **changes: Any) -> None:
        allowed = {"status", "result", "reply_ids", "send_status", "error_code", "usage", "checkpoint", "delivery"}
        if not changes or changes.keys() - allowed:
            raise ValueError("无效的 AI 运行记录字段")
        if "reply_ids" in changes:
            changes["reply_ids"] = _json([str(value) for value in changes["reply_ids"]])
        for name in ("usage", "checkpoint", "delivery"):
            if name in changes:
                changes[name] = _json(changes[name])
        fields = ", ".join(f"{name}=?" for name in changes)
        with self.lock, self.conn:
            self.conn.execute(
                f"UPDATE ai_runs SET {fields}, updated_at=? WHERE run_id=?",
                (*changes.values(), self.now(), run_id),
            )

    def get(self, run_id: str) -> dict[str, Any] | None:
        with self.lock:
            row = self.conn.execute("SELECT * FROM ai_runs WHERE run_id=?", (run_id,)).fetchone()
        return self._record(row) if row else None

    def begin_delivery(self, run_id: str, delivery: dict[str, Any]) -> bool:
        with self.lock, self.conn:
            return self.conn.execute(
                """UPDATE ai_runs SET send_status='sending', delivery=?, updated_at=?
                   WHERE run_id=? AND status='completed' AND send_status='pending'""",
                (_json(delivery), self.now(), run_id),
            ).rowcount == 1

    def record_delivery(self, run_id: str, delivery: dict[str, Any], *, error_code: str = "") -> None:
        """迟到的真实回执可补齐投递状态；本地等待超时不能覆盖已确认的结果。"""
        status = delivery["status"]
        if status not in {"sent", "failed", "unknown"}:
            raise ValueError("无效的投递完成状态")
        with self.lock, self.conn:
            self.conn.execute(
                """UPDATE ai_runs SET send_status=?, delivery=?,
                   reply_ids=CASE WHEN ?='sent' THEN ? ELSE reply_ids END,
                   error_code=CASE WHEN ?='sent' AND error_code LIKE 'delivery_%' THEN ''
                                   WHEN ?!='sent' THEN ? ELSE error_code END,
                   updated_at=? WHERE run_id=?
                   AND send_status IN ('sending', 'unknown')""",
                (status, _json(delivery), status, _json(delivery.get("message_ids", [])),
                 status, status, error_code, self.now(), run_id),
            )

    def mark_delivery_unknown(self, run_id: str) -> bool:
        """本地等待结束时，只补记尚未取得结果的在途投递。"""
        with self.lock, self.conn:
            return self.conn.execute(
                """UPDATE ai_runs SET send_status='unknown', error_code='delivery_unknown', updated_at=?,
                   delivery=json_set(delivery, '$.status', 'unknown', '$.error_code', 'delivery_unknown')
                   WHERE run_id=? AND send_status='sending'""",
                (self.now(), run_id),
            ).rowcount == 1

    def cancel_delivery(self, run_id: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                """UPDATE ai_runs SET
                   delivery=json_set(delivery, '$.reason', 'cancelled', '$.status',
                       CASE WHEN send_status='pending' THEN 'skipped' ELSE 'unknown' END),
                   send_status=CASE WHEN send_status='pending' THEN 'skipped' ELSE 'unknown' END,
                   updated_at=? WHERE run_id=? AND send_status IN ('pending', 'sending')""",
                (self.now(), run_id),
            )

    def finish_pending_delivery(self, run_id: str, status: str, error_code: str) -> bool:
        """只关闭尚未领取的投递，不能把在途消息记成未发送。"""
        if status not in {"failed", "skipped"}:
            raise ValueError("无效的发送准备结束状态")
        with self.lock, self.conn:
            return self.conn.execute(
                """UPDATE ai_runs SET send_status=?, error_code=?, updated_at=?,
                   delivery=json_set(delivery, '$.status', ?, '$.attempts', 0)
                   WHERE run_id=? AND send_status='pending'""",
                (status, error_code, self.now(), status, run_id),
            ).rowcount == 1

    def find_reply(self, source: dict[str, Any], message_id: str) -> dict[str, Any] | None:
        with self.lock:
            row = self.conn.execute(
                """SELECT r.* FROM ai_runs r
                WHERE r.send_status='sent'
                  AND json_extract(r.source, '$.self_id')=?
                  AND json_extract(r.source, '$.message_type')=?
                  AND json_extract(r.source, '$.location_id')=?
                  AND EXISTS(SELECT 1 FROM json_each(r.reply_ids) WHERE value=?)
                ORDER BY r.created_at DESC LIMIT 1""",
                (source["self_id"], source["message_type"], source["location_id"], str(message_id)),
            ).fetchone()
        return self._record(row) if row else None

    def recover(self) -> int:
        with self.lock, self.conn:
            # 发送已发起但没有持久化回执，无法断言是否投递；启动时不自动重发。
            self.conn.execute(
                """UPDATE ai_runs SET send_status='unknown',
                   delivery=json_set(delivery, '$.status', 'unknown'), updated_at=?
                   WHERE send_status='sending'""", (self.now(),),
            )
            cursor = self.conn.execute(
                """UPDATE ai_runs SET status='interrupted',
                   send_status=CASE WHEN send_status IN ('sent', 'unknown') THEN send_status ELSE 'skipped' END,
                   error_code='process_interrupted', updated_at=?
                   WHERE status IN ('running', 'waiting_tool') AND provider!='gpt_image'""",
                (self.now(),),
            )
            return cursor.rowcount

    def unfinished(self) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                "SELECT * FROM ai_runs WHERE status IN ('running', 'waiting_tool') AND provider!='gpt_image' ORDER BY created_at",
            ).fetchall()
        return [self._record(row) for row in rows]

    def cleanup(self, now: float | None = None) -> int:
        with self.lock, self.conn:
            cursor = self.conn.execute(
                """DELETE FROM ai_runs WHERE expires_at<=?
                   AND status NOT IN ('running', 'waiting_tool')
                   AND send_status NOT IN ('pending', 'sending', 'unknown')
                   AND NOT EXISTS(SELECT 1 FROM ai_image_operations o WHERE o.run_id=ai_runs.run_id
                       AND (o.status IN ('preparing', 'running') OR (o.status='completed'
                            AND o.send_status IN ('pending', 'sending', 'failed', 'unknown', 'skipped'))))""",
                (self.now() if now is None else now,),
            )
            return cursor.rowcount

    @staticmethod
    def _record(row: Any) -> dict[str, Any]:
        record = dict(row)
        record["source"] = json.loads(record["source"])
        record["reply_ids"] = json.loads(record["reply_ids"])
        for name in ("usage", "checkpoint", "delivery"):
            record[name] = json.loads(record[name])
        return record


class AiImageRepository(SQLiteRepository):
    """图片物理缓存可共享；每个可读引用始终属于一个 QQ 号。"""

    _PROTECTED = """(
        EXISTS(SELECT 1 FROM ai_runs r WHERE
            (r.run_id=i.run_id OR EXISTS(SELECT 1 FROM ai_image_uses u
                WHERE u.image_id=i.image_id AND u.run_id=r.run_id))
            AND (r.status IN ('running', 'waiting_tool')
                 OR (r.status='completed' AND r.send_status IN ('pending', 'sending', 'unknown'))))
        OR EXISTS(SELECT 1 FROM ai_image_operations o WHERE
            (o.status='completed' AND o.send_status IN ('pending', 'sending', 'failed', 'unknown', 'skipped')
                AND EXISTS(SELECT 1 FROM json_each(o.image_ids) WHERE value=i.image_id))
            OR (o.status IN ('preparing', 'running')
                AND EXISTS(SELECT 1 FROM json_each(o.input_ids) WHERE value=i.image_id)))
    )"""

    def save(self, record: dict[str, Any]) -> str:
        now = self.now()
        with self.lock, self.conn:
            row = self.conn.execute(
                """INSERT INTO ai_images(
                    image_id, user_id, source, cache_path, media_type, checksum,
                    processing_version, byte_size, width, height, status, run_id,
                    created_at, updated_at, expires_at
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ready', ?, ?, ?, ?)
                ON CONFLICT(user_id, checksum, processing_version) DO UPDATE SET
                    source=excluded.source, cache_path=excluded.cache_path,
                    media_type=excluded.media_type, byte_size=excluded.byte_size,
                    width=excluded.width, height=excluded.height, status='ready',
                    run_id=excluded.run_id, updated_at=excluded.updated_at,
                    expires_at=excluded.expires_at
                RETURNING image_id""",
                (record["image_id"], str(record["user_id"]), _json(record["source"]),
                 record["cache_path"], record["media_type"], record["checksum"],
                 record["processing_version"], record["byte_size"], record["width"],
                 record["height"], record.get("run_id"), now, now, record["expires_at"]),
            ).fetchone()
            image_id = str(row["image_id"])
            if record.get("run_id"):
                self.conn.execute(
                    "INSERT OR IGNORE INTO ai_image_uses(image_id, run_id) VALUES(?, ?)",
                    (image_id, record["run_id"]),
                )
            return image_id

    def get(self, image_id: str, user_id: str) -> dict[str, Any] | None:
        with self.lock:
            row = self.conn.execute(
                "SELECT * FROM ai_images WHERE image_id=? AND user_id=?",
                (str(image_id), str(user_id)),
            ).fetchone()
        if row is None:
            return None
        record = dict(row)
        record["source"] = json.loads(record["source"])
        return record

    def find(self, user_id: str, checksum: str, version: str) -> dict[str, Any] | None:
        with self.lock:
            row = self.conn.execute(
                "SELECT image_id FROM ai_images WHERE user_id=? AND checksum=? AND processing_version=?",
                (str(user_id), checksum, version),
            ).fetchone()
        return self.get(row["image_id"], user_id) if row else None

    def protect(self, image_id: str, user_id: str, run_id: str) -> None:
        with self.lock, self.conn:
            cursor = self.conn.execute(
                "UPDATE ai_images SET run_id=? WHERE image_id=? AND user_id=?",
                (run_id, image_id, str(user_id)),
            )
            if cursor.rowcount:
                self.conn.execute(
                    "INSERT OR IGNORE INTO ai_image_uses(image_id, run_id) VALUES(?, ?)", (image_id, run_id),
                )

    def is_protected(self, image_id: str, user_id: str) -> bool:
        with self.lock:
            return self.conn.execute(
                f"SELECT 1 FROM ai_images i WHERE i.image_id=? AND i.user_id=? AND {self._PROTECTED}",
                (image_id, str(user_id)),
            ).fetchone() is not None

    def associate_sent(self, image_id: str, user_id: str, source: dict[str, Any]) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "UPDATE ai_images SET source=?, updated_at=? WHERE image_id=? AND user_id=?",
                (_json(source), self.now(), image_id, str(user_id)),
            )

    def expired(self, now: float) -> list[dict[str, Any]]:
        with self.lock:
            rows = self.conn.execute(
                f"""SELECT i.image_id, i.cache_path FROM ai_images i
                WHERE i.expires_at<=? AND i.status='ready'
                  AND NOT {self._PROTECTED}""",
                (now,),
            ).fetchall()
        return [dict(row) for row in rows]

    def expire(self, image_id: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                "UPDATE ai_images SET status='expired', cache_path='' WHERE image_id=?",
                (image_id,),
            )

    def path_in_use(self, cache_path: str) -> bool:
        with self.lock:
            return self.conn.execute(
                "SELECT 1 FROM ai_images WHERE cache_path=? AND status='ready' LIMIT 1",
                (cache_path,),
            ).fetchone() is not None

    def cleanup_records(self, before: float) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                f"""DELETE FROM ai_images WHERE image_id IN (
                    SELECT i.image_id FROM ai_images i WHERE i.status='expired'
                    AND i.expires_at<? AND NOT {self._PROTECTED})""",
                (before,),
            )
