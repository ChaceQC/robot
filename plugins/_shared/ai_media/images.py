from __future__ import annotations

import base64
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable
from uuid import uuid4

from robot_core.foundation.paths import DATA_DIR

from .image_inputs import ImageInputError, image_extension, read_image_bytes

if TYPE_CHECKING:
    from plugins.ai_talk.settings.runtime import TalkSettings


PROCESSING_VERSION = "validated-source-v1"
_CACHE_NAME = re.compile(r"^[0-9a-f]{64}\.(png|jpg|webp)$")
_CACHE_LOCK = threading.RLock()
# 解码置于可终止的子进程；future.result(timeout) 无法终止正在解码的线程。
_VALIDATE_IMAGE = """
import io, json, sys, warnings
try:
    from PIL import Image
except ImportError:
    sys.exit(4)
try:
    warnings.simplefilter("error", Image.DecompressionBombWarning)
    payload = sys.stdin.buffer.read()
    with Image.open(io.BytesIO(payload)) as image:
        width, height = image.size
        if width <= 0 or height <= 0 or width * height > int(sys.argv[1]):
            sys.exit(2)
        if image.format not in ("PNG", "JPEG", "WEBP"):
            sys.exit(5)
        if getattr(image, "n_frames", 1) != 1:
            sys.exit(3)
        media_type = Image.MIME[image.format]
        image.verify()
    with Image.open(io.BytesIO(payload)) as image:
        image.load()
    print(json.dumps({"width": width, "height": height, "media_type": media_type}))
except Exception:
    sys.exit(5)
"""


def validate_image(content: bytes, settings: TalkSettings) -> dict[str, Any]:
    if importlib.util.find_spec("PIL") is None:
        raise ImageInputError("图片处理依赖 Pillow 未安装；文字聊天仍可使用。")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-c", _VALIDATE_IMAGE, str(settings.max_image_pixels)],
            input=content, capture_output=True, timeout=settings.image_decode_seconds,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise ImageInputError("图片解码超时，请缩小图片后重试。") from exc
    if result.returncode == 2:
        raise ImageInputError(f"图片像素超过 {settings.max_image_pixels} 上限，请缩小图片。")
    if result.returncode == 3:
        raise ImageInputError("当前仅支持静态图片，请选取需要讨论的一帧。")
    if result.returncode == 4:
        raise ImageInputError("图片处理依赖 Pillow 未安装；文字聊天仍可使用。")
    if result.returncode:
        raise ImageInputError("图片损坏或无法解码，请重新发送 PNG、JPEG 或 WebP 图片。")
    return json.loads(result.stdout.decode("utf-8"))


class ImageStore:
    def __init__(self, storage: Any, reply: Any, root: Path | None = None) -> None:
        self.storage = storage
        self.repository = storage.repositories.ai_image
        self.reply = reply
        self.root = (root or DATA_DIR / "ai_talk" / "images").resolve()
        self._lock = _CACHE_LOCK
        self._last_cleanup = 0.0

    def _path(self, name: str) -> Path:
        if not _CACHE_NAME.fullmatch(name):
            raise ImageInputError("图片缓存引用无效，请重新提供图片。")
        path = (self.root / name).resolve()
        if path.parent != self.root:
            raise ImageInputError("图片缓存引用超出允许目录。")
        return path

    @staticmethod
    def _check_limits(record: dict[str, Any], settings: TalkSettings) -> None:
        if record["byte_size"] > settings.max_image_bytes:
            raise ImageInputError("历史图片超过当前体积上限，请调整设置或重新提供较小图片。")
        if record["width"] * record["height"] > settings.max_image_pixels:
            raise ImageInputError("历史图片超过当前像素上限，请调整设置或重新提供较小图片。")

    def capture(
        self, user_id: str, segment: dict[str, Any], source: dict[str, Any],
        run_id: str, settings: TalkSettings, check_cancelled: Callable[[], None],
    ) -> str:
        content = read_image_bytes(
            self.reply, segment, max_bytes=settings.max_image_bytes, check_cancelled=check_cancelled,
        )
        return self.capture_bytes(user_id, content, source, run_id, settings, check_cancelled)

    def capture_bytes(
        self, user_id: str, content: bytes, source: dict[str, Any], run_id: str,
        settings: TalkSettings, check_cancelled: Callable[[], None],
    ) -> str:
        if not content or len(content) > settings.max_image_bytes:
            raise ImageInputError("图片为空或超过当前体积上限。")
        checksum = hashlib.sha256(content).hexdigest()
        existing = self.repository.find(user_id, checksum, PROCESSING_VERSION)
        if existing:
            self._check_limits(existing, settings)
            dimensions = {key: existing[key] for key in ("width", "height", "media_type")}
        else:
            dimensions = validate_image(content, settings)
        check_cancelled()
        record = {
            **dimensions, "image_id": uuid4().hex, "user_id": str(user_id),
            "source": source, "cache_path": checksum + image_extension(content),
            "checksum": checksum, "processing_version": PROCESSING_VERSION,
            "byte_size": len(content), "run_id": run_id,
            "expires_at": time.time() + settings.image_retention_days * 86400,
        }
        with self._lock:
            check_cancelled()
            self.root.mkdir(parents=True, exist_ok=True)
            path = self._path(record["cache_path"])
            valid_file = path.is_file() and self._read_bytes(path, settings.max_image_bytes, checksum) is not None
            if not valid_file:
                temporary = self.root / f"{uuid4().hex}.part"
                try:
                    with temporary.open("xb") as handle:
                        handle.write(content)
                        handle.flush()
                        os.fsync(handle.fileno())
                    if self._read_bytes(temporary, settings.max_image_bytes, checksum) is None:
                        raise ImageInputError("图片缓存写入校验失败。")
                    temporary.replace(path)
                finally:
                    temporary.unlink(missing_ok=True)
            check_cancelled()
            return self.repository.save(record)

    @staticmethod
    def _read_bytes(path: Path, max_bytes: int, checksum: str) -> bytes | None:
        try:
            with path.open("rb") as handle:
                content = handle.read(max_bytes + 1)
        except OSError:
            return None
        if len(content) > max_bytes or hashlib.sha256(content).hexdigest() != checksum:
            return None
        return content

    def load_bytes(
        self, image_id: str, user_id: str, run_id: str, settings: TalkSettings,
        check_cancelled: Callable[[], None],
    ) -> tuple[dict[str, Any], bytes]:
        check_cancelled()
        with self._lock:
            record = self.repository.get(image_id, user_id)
            if record is None:
                raise ImageInputError("图片已过期、不存在或不属于当前 QQ 号，请重新引用或提供图片。")
            self._check_limits(record, settings)
            protected = self.repository.is_protected(image_id, user_id)
            self.repository.protect(image_id, user_id, run_id)
            content = None
            if record["status"] == "ready" and (record["expires_at"] > time.time() or protected) and record["cache_path"]:
                content = self._read_bytes(
                    self._path(record["cache_path"]), settings.max_image_bytes, record["checksum"],
                )
        if content is None:
            source = record["source"]
            message_id = source.get("message_id")
            if not message_id:
                raise ImageInputError("图片缓存已过期且没有可恢复的原消息，请重新提供图片。")
            try:
                event = self.reply.get_msg(message_id)
            except Exception as exc:
                raise ImageInputError("图片缓存已过期，原消息也无法读取，请重新提供图片。") from exc
            if not isinstance(event, dict):
                raise ImageInputError("原图片消息已失效，请重新提供图片。")
            if event.get("message_type", source["message_type"]) != source["message_type"] or (
                source["message_type"] == "group"
                and str(event.get("group_id", source["location_id"])) != source["location_id"]
            ):
                raise ImageInputError("原图片消息来源不匹配，请重新提供图片。")
            segments = event.get("message")
            index = source.get("segment_index")
            if isinstance(segments, list) and type(source.get("generated_index")) is int:
                segments = [part for part in segments if isinstance(part, dict) and part.get("type") == "image"]
                index = source["generated_index"]
            if not isinstance(segments, list) or not isinstance(index, int) or not 0 <= index < len(segments):
                raise ImageInputError("原消息中的图片已失效，请重新提供图片。")
            segment = segments[index]
            if not isinstance(segment, dict) or segment.get("type") != "image":
                raise ImageInputError("原消息中的图片已变化，请重新提供图片。")
            content = read_image_bytes(
                self.reply, segment, max_bytes=settings.max_image_bytes, check_cancelled=check_cancelled,
            )
            if hashlib.sha256(content).hexdigest() != record["checksum"]:
                raise ImageInputError("重新获取的图片与历史图片不同，请作为新图片提供。")
            # 使用已取得的字节，避免重复下载；checksum 和归属保持不变。
            self.capture_bytes(user_id, content, source, run_id, settings, check_cancelled)
        check_cancelled()
        return record, content

    def resolve(
        self, image_id: str, user_id: str, run_id: str, settings: TalkSettings,
        check_cancelled: Callable[[], None],
    ) -> dict[str, Any]:
        record, content = self.load_bytes(image_id, user_id, run_id, settings, check_cancelled)
        return {
            "type": "input_image", "detail": "auto",
            "image_url": f"data:{record['media_type']};base64,{base64.b64encode(content).decode('ascii')}",
        }

    def import_published(
        self, image_id: str, user_id: str, source: dict[str, Any], run_id: str,
        settings: TalkSettings, check_cancelled: Callable[[], None],
    ) -> str:
        # 只允许当前真实引用中已确认投递的图片；不能由模型给出他人的 QQ 号扩大访问。
        published = self.storage.repositories.ai_run.find_reply(source, source.get("message_id", ""))
        if published is None or image_id not in published["checkpoint"].get("result_images", []):
            raise ImageInputError("引用图片没有匹配的已发送消息，请重新提供图片。")
        _, content = self.load_bytes(image_id, published["user_id"], run_id, settings, check_cancelled)
        if published["user_id"] == str(user_id):
            return image_id
        return self.capture_bytes(user_id, content, source, run_id, settings, check_cancelled)

    def associate_sent(
        self, image_ids: list[str], user_id: str, source: dict[str, Any], message_id: str,
    ) -> None:
        for index, image_id in enumerate(image_ids):
            self.repository.associate_sent(image_id, user_id, {
                **source, "message_id": message_id, "generated_index": index, "kind": "generated",
            })

    def cleanup(self, settings: TalkSettings, *, now: float | None = None, force: bool = False) -> None:
        current = time.time() if now is None else now
        with self._lock:
            if not force and current - self._last_cleanup < 3600:
                return
            self._last_cleanup = current
            expired = self.repository.expired(current)
            for record in expired:
                self.repository.expire(record["image_id"])
            for name in {record["cache_path"] for record in expired if record["cache_path"]}:
                if not self.repository.path_in_use(name):
                    self._path(name).unlink(missing_ok=True)
            if self.root.is_dir():
                for path in self.root.iterdir():
                    if path.is_symlink() or not path.is_file() or path.stat().st_mtime > current - 3600:
                        continue
                    if path.suffix == ".part" or (
                        _CACHE_NAME.fullmatch(path.name) and not self.repository.path_in_use(path.name)
                    ):
                        path.unlink(missing_ok=True)
            self.repository.cleanup_records(current - settings.record_retention_days * 86400)
            self.storage.repositories.image_operation.cleanup(current)
            self.storage.repositories.ai_run.cleanup(current)
