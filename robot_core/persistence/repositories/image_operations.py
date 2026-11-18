from __future__ import annotations

import json
from typing import Any
from uuid import uuid4

from robot_core.persistence.repositories.base import SQLiteRepository


COUNTER_NAMESPACE = "gpt_image"


def _json(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class ImageOperationRepository(SQLiteRepository):
    """两个生图入口共用的预约、结果、计次和投递记录。"""

    _initialized_worker: str | None = None

    def initialize_worker(self, worker_token: str) -> None:
        with self.lock:
            if self._initialized_worker != worker_token:
                self.recover(worker_token)
                self._initialized_worker = worker_token

    @staticmethod
    def _record(row: Any) -> dict[str, Any] | None:
        if row is None:
            return None
        record = dict(row)
        for key in ("input_ids", "image_ids", "delivery"):
            record[key] = json.loads(record[key])
        return record

    def get(self, operation_id: str, user_id: str) -> dict[str, Any] | None:
        with self.lock:
            return self._record(self.conn.execute(
                "SELECT * FROM ai_image_operations WHERE operation_id=? AND user_id=?",
                (operation_id, str(user_id)),
            ).fetchone())

    def reserve(
        self, *, user_id: str, request_key: str, signature: str, run_id: str,
        input_ids: list[str], worker_token: str, limit: int, capacity: int,
        retention_seconds: float, regenerate: bool,
    ) -> tuple[dict[str, Any] | None, str]:
        with self.lock, self.conn:
            row = self.conn.execute(
                "SELECT * FROM ai_image_operations WHERE request_key=? AND user_id=?",
                (request_key, str(user_id)),
            ).fetchone()
            if row is None and not regenerate:
                row = self.conn.execute(
                    """SELECT * FROM ai_image_operations WHERE user_id=? AND signature=?
                       AND status IN ('completed', 'unknown', 'preparing', 'running')
                       ORDER BY created_at DESC LIMIT 1""", (str(user_id), signature),
                ).fetchone()
            if row is not None:
                return self._record(row), "reused"
            if self.conn.execute(
                "SELECT 1 FROM ai_image_operations WHERE user_id=? AND status IN ('preparing', 'running')",
                (str(user_id),),
            ).fetchone():
                return None, "image_busy"
            used = self.conn.execute(
                "SELECT count FROM usage_counters WHERE namespace=? AND subject_id=?",
                (COUNTER_NAMESPACE, str(user_id)),
            ).fetchone()
            if used is not None and used[0] >= limit:
                return None, "image_quota"
            active = self.conn.execute(
                "SELECT COUNT(*) FROM ai_image_operations WHERE status IN ('preparing', 'running')",
            ).fetchone()[0]
            if active >= capacity:
                return None, "image_capacity"
            now = self.now()
            operation_id = uuid4().hex
            self.conn.execute(
                """INSERT INTO ai_image_operations(operation_id, request_key, user_id, signature,
                   run_id, worker_token, status, input_ids, created_at, updated_at, expires_at)
                   VALUES(?, ?, ?, ?, ?, ?, 'preparing', ?, ?, ?, ?)""",
                (operation_id, request_key, str(user_id), signature, run_id, worker_token,
                 _json(input_ids), now, now, now + retention_seconds),
            )
            return self.get(operation_id, user_id), "created"

    def start(self, operation_id: str, user_id: str) -> bool:
        with self.lock, self.conn:
            return self.conn.execute(
                """UPDATE ai_image_operations SET status='running', updated_at=?
                   WHERE operation_id=? AND user_id=? AND status='preparing'""",
                (self.now(), operation_id, str(user_id)),
            ).rowcount == 1

    def fail(self, operation_id: str, user_id: str, code: str, *, unknown: bool = False) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                """UPDATE ai_image_operations SET status=?, error_code=?, send_status='skipped', updated_at=?
                   WHERE operation_id=? AND user_id=? AND status IN ('preparing', 'running')""",
                ("unknown" if unknown else "failed", code, self.now(), operation_id, str(user_id)),
            )

    def complete(self, operation_id: str, user_id: str, image_ids: list[str]) -> dict[str, Any]:
        if not image_ids:
            raise ValueError("生成结果缺少图片")
        with self.lock, self.conn:
            record = self.get(operation_id, user_id)
            if record is None:
                raise ValueError("生成操作不存在")
            if record["charged"]:
                return record
            if record["status"] != "running":
                raise ValueError("生成操作状态不允许结算")
            for image_id in image_ids:
                if not self.conn.execute(
                    "SELECT 1 FROM ai_images WHERE image_id=? AND user_id=? AND status='ready'",
                    (image_id, str(user_id)),
                ).fetchone():
                    raise ValueError("生成图片尚未保存")
            now = self.now()
            self.conn.execute(
                """INSERT INTO usage_counters(namespace, subject_id, count, updated_at) VALUES(?, ?, 1, ?)
                   ON CONFLICT(namespace, subject_id) DO UPDATE SET count=count+1, updated_at=excluded.updated_at""",
                (COUNTER_NAMESPACE, str(user_id), now),
            )
            self.conn.execute(
                """UPDATE ai_image_operations SET status='completed', image_ids=?, charged=1,
                   send_status='pending', error_code='', updated_at=? WHERE operation_id=?""",
                (_json(image_ids), now, operation_id),
            )
            return self.get(operation_id, user_id)

    def latest_batch(self, user_id: str) -> list[dict[str, Any]]:
        with self.lock:
            latest = self.conn.execute(
                """SELECT * FROM ai_image_operations WHERE user_id=? AND status='completed'
                   ORDER BY updated_at DESC, created_at DESC LIMIT 1""", (str(user_id),),
            ).fetchone()
            if latest is None:
                return []
            rows = self.conn.execute(
                """SELECT * FROM ai_image_operations WHERE user_id=? AND status='completed'
                   AND (run_id=? OR operation_id=?) ORDER BY created_at""",
                (str(user_id), latest["run_id"], latest["operation_id"]),
            ).fetchall()
            return [self._record(row) for row in rows]

    def begin_delivery(
        self, operation_ids: list[str], user_id: str, run_id: str,
        delivery: dict[str, Any], *, explicit: bool = False,
    ) -> str:
        with self.lock, self.conn:
            records = [self.get(operation_id, user_id) for operation_id in operation_ids]
            if not records or any(record is None or record["status"] != "completed" for record in records):
                return "image_result_missing"
            for record in records:
                if record["send_status"] == "sending":
                    return "image_delivery_busy"
                if record["send_status"] == "unknown" and not explicit:
                    return "image_delivery_unknown"
            cursor = self.conn.execute(
                """UPDATE ai_runs SET send_status='sending', delivery=?, updated_at=?
                   WHERE run_id=? AND user_id=? AND status='completed' AND send_status='pending'""",
                (_json(delivery), self.now(), run_id, str(user_id)),
            )
            if cursor.rowcount != 1:
                return "delivery_already_started"
            for record in records:
                self.conn.execute(
                    """UPDATE ai_image_operations SET send_status='sending', delivery=?, updated_at=?
                       WHERE operation_id=?""",
                    (_json({**delivery, "run_id": run_id}), self.now(), record["operation_id"]),
                )
            return ""

    def record_delivery(
        self, operation_ids: list[str], user_id: str, run_id: str, delivery: dict[str, Any],
    ) -> None:
        status = delivery["status"]
        if status not in {"sent", "failed", "unknown"}:
            raise ValueError("无效的图片投递状态")
        with self.lock, self.conn:
            for operation_id in operation_ids:
                self.conn.execute(
                    """UPDATE ai_image_operations SET send_status=?, delivery=?, updated_at=?
                       WHERE operation_id=? AND user_id=? AND json_extract(delivery, '$.run_id')=?
                       AND send_status IN ('sending', 'unknown')""",
                    (status, _json({**delivery, "run_id": run_id}), self.now(), operation_id, str(user_id), run_id),
                )

    def mark_delivery_unknown(self, operation_ids: list[str], user_id: str, run_id: str) -> None:
        with self.lock, self.conn:
            self.conn.executemany(
                """UPDATE ai_image_operations SET send_status='unknown', updated_at=?,
                   delivery=json_set(delivery, '$.status', 'unknown', '$.error_code', 'delivery_unknown')
                   WHERE operation_id=? AND user_id=? AND json_extract(delivery, '$.run_id')=?
                   AND send_status='sending'""",
                ((self.now(), operation_id, str(user_id), run_id) for operation_id in operation_ids),
            )

    def recover(self, worker_token: str) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                """UPDATE ai_image_operations SET
                   error_code=CASE WHEN status='running' THEN 'generation_unknown' ELSE 'process_interrupted' END,
                   status=CASE WHEN status='running' THEN 'unknown' ELSE 'failed' END,
                   send_status='skipped', updated_at=?
                   WHERE status IN ('preparing', 'running') AND worker_token!=?""",
                (self.now(), worker_token),
            )
            self.conn.execute(
                """UPDATE ai_runs SET status='interrupted', error_code='process_interrupted',
                   send_status=CASE WHEN send_status='sending' THEN 'unknown' ELSE 'skipped' END, updated_at=?
                   WHERE provider='gpt_image' AND status IN ('running', 'waiting_tool')
                   AND json_extract(checkpoint, '$.worker_token') IS NOT NULL
                   AND json_extract(checkpoint, '$.worker_token')!=?""",
                (self.now(), worker_token),
            )
            self.conn.execute(
                """UPDATE ai_image_operations SET send_status='unknown',
                   delivery=json_set(delivery, '$.status', 'unknown'), updated_at=?
                   WHERE send_status='sending' AND json_extract(delivery, '$.worker_token')!=?""",
                (self.now(), worker_token),
            )
            self.conn.execute(
                """UPDATE ai_runs SET send_status='unknown',
                   delivery=json_set(delivery, '$.status', 'unknown'), updated_at=?
                   WHERE send_status='sending' AND json_extract(delivery, '$.worker_token') IS NOT NULL
                   AND json_extract(delivery, '$.worker_token')!=?""", (self.now(), worker_token),
            )

    def cleanup(self, now: float) -> None:
        with self.lock, self.conn:
            self.conn.execute(
                """DELETE FROM ai_image_operations WHERE expires_at<=?
                   AND (status IN ('failed', 'unknown') OR (status='completed' AND send_status='sent'))""",
                (now,),
            )
