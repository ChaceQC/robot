from __future__ import annotations

import base64
import ipaddress
import socket
import time
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urljoin, urlsplit

import requests


MAX_EDIT_INPUTS = 16
MAX_SOURCE_IMAGE_BYTES = 25 * 1024 * 1024
MAX_REDIRECTS = 3


class ImageInputError(ValueError):
    """消息中的图片无法读取或超出输入限制。"""


def _size_error(max_bytes: int) -> ImageInputError:
    return ImageInputError(f"图片超过单图 {max_bytes / (1024 * 1024):g} MiB 上限。")


def _validated_remote_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ImageInputError("图片地址不是有效的 HTTP 图片地址。")
    if parsed.username or parsed.password:
        raise ImageInputError("图片地址无效。")
    try:
        addresses = socket.getaddrinfo(parsed.hostname, parsed.port or (443 if parsed.scheme == "https" else 80))
    except (OSError, ValueError) as exc:
        raise ImageInputError("无法连接到图片地址。") from exc
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise ImageInputError("图片地址不可访问。")
    return url


def download_image(url: str, max_bytes: int, check: Callable[[], None] = lambda: None) -> bytes:
    current_url = url
    deadline = time.monotonic() + 30
    for redirect_count in range(MAX_REDIRECTS + 1):
        check()
        _validated_remote_url(current_url)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ImageInputError("下载图片超时。")
        try:
            response_context = requests.get(
                current_url, stream=True, timeout=(5, min(30, remaining)), allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise ImageInputError("下载图片失败。") from exc
        with response_context as response:
            if response.is_redirect or response.is_permanent_redirect:
                if redirect_count == MAX_REDIRECTS:
                    raise ImageInputError("图片地址跳转次数过多。")
                location = response.headers.get("Location")
                if not location:
                    raise ImageInputError("图片地址跳转失败。")
                current_url = urljoin(current_url, location)
                continue
            try:
                response.raise_for_status()
                content_length = response.headers.get("Content-Length")
                if content_length and int(content_length) > max_bytes:
                    raise _size_error(max_bytes)
                chunks: list[bytes] = []
                total = 0
                for chunk in response.iter_content(chunk_size=64 * 1024):
                    check()
                    if time.monotonic() > deadline:
                        raise ImageInputError("下载图片超时。")
                    if not chunk:
                        continue
                    total += len(chunk)
                    if total > max_bytes:
                        raise _size_error(max_bytes)
                    chunks.append(chunk)
            except ValueError as exc:
                if isinstance(exc, ImageInputError):
                    raise
                raise ImageInputError("图片的大小信息无效。") from exc
            except requests.RequestException as exc:
                raise ImageInputError("下载图片失败。") from exc
            return b"".join(chunks)
    raise ImageInputError("读取图片失败。")


def _image_bytes_from_base64(value: str, max_bytes: int) -> bytes | None:
    if value.startswith("base64://"):
        encoded = value[len("base64://"):]
    elif value.startswith("data:image/") and "," in value:
        header, encoded = value.split(",", 1)
        if ";base64" not in header:
            return None
    else:
        return None
    if len(encoded) > (max_bytes * 4 // 3) + 8:
        raise _size_error(max_bytes)
    try:
        content = base64.b64decode(encoded, validate=True)
    except ValueError as exc:
        raise ImageInputError("消息里的图片数据无效。") from exc
    if len(content) > max_bytes:
        raise _size_error(max_bytes)
    return content


def _napcat_image_source(client: Any, file_value: str, max_bytes: int) -> tuple[bytes | None, str | None]:
    try:
        result = client.data_of(client.request("/get_image", {"file": file_value}, timeout=30), {})
    except Exception:
        return None, None
    if not isinstance(result, dict):
        return None, None
    local_file = result.get("file")
    if isinstance(local_file, str):
        # 只接受可信 NapCat API 返回的本机路径，绝不读取用户消息里的任意路径。
        path = Path(local_file)
        try:
            if path.is_file():
                with path.open("rb") as handle:
                    content = handle.read(max_bytes + 1)
                if len(content) > max_bytes:
                    raise _size_error(max_bytes)
                return content, None
        except OSError:
            pass
    url = result.get("url")
    return None, url if isinstance(url, str) and url else None


def image_extension(content: bytes) -> str:
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if content.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP":
        return ".webp"
    if content.startswith((b"GIF87a", b"GIF89a")):
        raise ImageInputError("GIF 不支持作为编辑输入，请使用 PNG、JPEG 或 WebP 静态图片。")
    raise ImageInputError("图片格式不受支持；请使用 PNG、JPEG 或 WebP。")


def read_image_bytes(
    client: Any, segment: dict[str, Any], *,
    max_bytes: int = MAX_SOURCE_IMAGE_BYTES,
    check_cancelled: Callable[[], None] = lambda: None,
) -> bytes:
    max_bytes = min(max_bytes, MAX_SOURCE_IMAGE_BYTES)
    check_cancelled()
    data = segment.get("data")
    if not isinstance(data, dict):
        raise ImageInputError("图片消息段不可读取。")
    file_value = str(data.get("file") or "").strip()
    image_url = str(data.get("url") or "").strip()
    content = _image_bytes_from_base64(file_value, max_bytes) if file_value else None
    error: ImageInputError | None = None
    urls = [image_url] if image_url else []
    if file_value.startswith(("http://", "https://")) and file_value not in urls:
        urls.append(file_value)
    for url in urls:
        if content is not None:
            break
        try:
            content = download_image(url, max_bytes, check_cancelled)
        except ImageInputError as exc:
            error = exc
    opaque_file = bool(file_value) and not any(char in file_value for char in ("/", "\\", ":"))
    if content is None and opaque_file:
        check_cancelled()
        content, returned_url = _napcat_image_source(client, file_value, max_bytes)
        if content is None and returned_url:
            content = download_image(returned_url, max_bytes, check_cancelled)
    if not content:
        raise error or ImageInputError("无法从 NapCat 读取消息中的图片。")
    check_cancelled()
    image_extension(content)
    return content


def materialize_image(client: Any, segment: dict[str, Any], output_dir: Path, index: int) -> Path:
    content = read_image_bytes(client, segment)
    path = output_dir / f"input-{index}{image_extension(content)}"
    path.write_bytes(content)
    return path
