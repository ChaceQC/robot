from __future__ import annotations

import base64
import hashlib
import json
import subprocess
import sys
import time
from typing import Any, Callable
from uuid import uuid4

from plugins.gpt_image.services.image_inputs import ImageInputError


PROCESSING_VERSION = "validated-gif-v1"
MAX_GIF_FRAMES = 60

# 和静态图片一样，将解码放在可终止的子进程中。
_VALIDATE_GIF = """
import io, json, sys, warnings
try:
    from PIL import Image
except ImportError:
    sys.exit(4)
try:
    warnings.simplefilter("error", Image.DecompressionBombWarning)
    with Image.open(io.BytesIO(sys.stdin.buffer.read())) as image:
        if image.format != "GIF":
            sys.exit(6)
        frames = image.n_frames
        if frames < 1:
            sys.exit(5)
        if frames > int(sys.argv[2]):
            sys.exit(3)
        for index in range(frames):
            image.seek(index)
            width, height = image.size
            if width <= 0 or height <= 0 or width * height > int(sys.argv[1]):
                sys.exit(2)
            image.load()
        print(json.dumps({"width": width, "height": height}))
except Exception:
    sys.exit(5)
"""


def capture_gif(
    images: Any, user_id: str, content: bytes, source: dict[str, Any], run_id: str,
    settings: Any, check_cancelled: Callable[[], None],
) -> str:
    if not content or len(content) > settings.max_image_bytes:
        raise ImageInputError("GIF 为空或超过当前体积上限。")
    check_cancelled()
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-c", _VALIDATE_GIF, str(settings.max_image_pixels), str(MAX_GIF_FRAMES)],
            input=content, capture_output=True, timeout=settings.image_decode_seconds,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as exc:
        raise ImageInputError("GIF 解码超时，请缩小图片后重试。") from exc
    if result.returncode == 2:
        raise ImageInputError(f"GIF 像素超过 {settings.max_image_pixels} 上限。")
    if result.returncode == 3:
        raise ImageInputError(f"GIF 帧数超过 {MAX_GIF_FRAMES} 上限。")
    if result.returncode == 4:
        raise ImageInputError("图片处理依赖 Pillow 未安装。")
    if result.returncode == 6:
        raise ImageInputError("上游返回的内容不是 GIF。")
    if result.returncode:
        raise ImageInputError("GIF 损坏或无法解码。")
    dimensions = json.loads(result.stdout.decode("utf-8"))
    checksum = hashlib.sha256(content).hexdigest()
    record = {
        **dimensions, "image_id": uuid4().hex, "user_id": str(user_id),
        "source": source, "cache_path": "", "media_type": "image/gif",
        "checksum": checksum, "processing_version": PROCESSING_VERSION,
        "byte_size": len(content), "run_id": run_id,
        "expires_at": time.time() + settings.image_retention_days * 86400,
    }
    with images._lock:
        check_cancelled()
        root = images.root.parent / "gpt_image_gifs"
        root.mkdir(parents=True, exist_ok=True)
        temporary = root / f"{uuid4().hex}.part"
        try:
            temporary.write_bytes(content)
            temporary.replace(root / f"{checksum}.gif")
        finally:
            temporary.unlink(missing_ok=True)
        check_cancelled()
        return images.repository.save(record)


def resolve_gif(
    images: Any, record: dict[str, Any], user_id: str, run_id: str,
    settings: Any, check_cancelled: Callable[[], None],
) -> dict[str, Any]:
    check_cancelled()
    with images._lock:
        images._check_limits(record, settings)
        protected = images.repository.is_protected(record["image_id"], user_id)
        if record["status"] != "ready" or (record["expires_at"] <= time.time() and not protected):
            raise ImageInputError("GIF 缓存已过期，请重新生成图片。")
        images.repository.protect(record["image_id"], user_id, run_id)
        content = images._read_bytes(
            images.root.parent / "gpt_image_gifs" / f"{record['checksum']}.gif",
            settings.max_image_bytes, record["checksum"],
        )
    if content is None:
        raise ImageInputError("GIF 缓存不存在或已损坏，请重新生成图片。")
    check_cancelled()
    return {
        "type": "input_image", "detail": "auto",
        "image_url": f"data:image/gif;base64,{base64.b64encode(content).decode('ascii')}",
    }


def cleanup_gifs(images: Any, settings: Any) -> None:
    """清理共享图片清理流程已经过期的 GIF 和未引用的缓存。"""
    with images._lock:
        root = images.root.parent / "gpt_image_gifs"
        if not root.is_dir():
            return
        with images.storage._lock:
            retained = {
                row[0] for row in images.storage._conn.execute(
                    "SELECT DISTINCT checksum FROM ai_images WHERE media_type='image/gif' AND status='ready'"
                )
            }
        for path in root.iterdir():
            if path.is_symlink() or not path.is_file():
                continue
            if path.suffix == ".part" or (path.suffix == ".gif" and path.stem not in retained):
                path.unlink(missing_ok=True)
