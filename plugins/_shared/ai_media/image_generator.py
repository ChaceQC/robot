from __future__ import annotations

import base64
from contextlib import ExitStack
from pathlib import Path
from typing import Any

from openai import OpenAI
import requests

from .image_inputs import MAX_SOURCE_IMAGE_BYTES, download_image


REQUEST_TIMEOUT_SECONDS = 300


def _encoded_images(items: Any) -> list[str]:
    encoded_images: list[str] = []
    for item in items or []:
        encoded = item.get("b64_json") if isinstance(item, dict) else getattr(item, "b64_json", None)
        if encoded:
            base64.b64decode(encoded, validate=True)
        else:
            url = item.get("url") if isinstance(item, dict) else getattr(item, "url", None)
            if not url:
                raise RuntimeError("Images API response did not contain b64_json or url")
            content = download_image(url, MAX_SOURCE_IMAGE_BYTES)
            encoded = base64.b64encode(content).decode("ascii")
        encoded_images.append(encoded)
    if not encoded_images:
        raise RuntimeError("Images API returned no images")
    return encoded_images


def _edit_multiple_images(
    *,
    base_url: str,
    api_key: str,
    input_images: list[Path],
    request: dict[str, object],
    timeout_seconds: float = REQUEST_TIMEOUT_SECONDS,
) -> list[str]:
    content_types = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }
    files: list[tuple[str, tuple[str, Any, str]]] = []
    with ExitStack() as stack:
        for path in input_images:
            content_type = content_types.get(path.suffix.lower())
            if not content_type:
                raise ValueError("Unsupported input image format")
            image_file = stack.enter_context(path.open("rb"))
            # Repeat the singular multipart key for each file. This endpoint
            # requires uploaded files under `image` (it rejects `images`).
            files.append(("image", (path.name, image_file, content_type)))

        form_data = {name: str(value) for name, value in request.items()}
        with requests.post(
            f"{base_url.rstrip('/')}/images/edits",
            headers={"Authorization": f"Bearer {api_key}"},
            data=form_data,
            files=files,
            timeout=timeout_seconds,
        ) as response:
            response.raise_for_status()
            try:
                payload = response.json()
            except ValueError as exc:
                raise RuntimeError("Images API response was not valid JSON") from exc

    if not isinstance(payload, dict):
        raise RuntimeError("Images API response was not a JSON object")
    return _encoded_images(payload.get("data"))


def generate_images(
    *,
    prompt: str,
    base_url: str,
    api_key: str,
    model: str,
    input_images: list[Path],
    size: str = "1024x1024",
    quality: str = "high",
    output_format: str = "png",
    timeout_seconds: float = REQUEST_TIMEOUT_SECONDS,
) -> list[str]:
    request: dict[str, object] = {
        "model": model,
        "prompt": prompt,
        "size": size,
        "quality": quality,
        "output_format": output_format,
        "n": 1,
    }
    if output_format == "gif":
        # GIF 请求最多 16 帧，每帧 120 毫秒，总时长约为 2 秒。
        request.update(frame_count=16, frame_duration_ms=120)

    if len(input_images) > 1:
        # This provider accepts multi-image edits as repeated `image` fields;
        # the SDK emits `image[]`, which the provider does not recognize.
        return _edit_multiple_images(
            base_url=base_url,
            api_key=api_key,
            input_images=input_images,
            request=request,
            timeout_seconds=timeout_seconds,
        )

    if output_format == "gif":
        request["extra_body"] = {
            "frame_count": request.pop("frame_count"),
            "frame_duration_ms": request.pop("frame_duration_ms"),
        }

    # 生成是否成功可能在传输超时时未知，由共享操作服务记录；SDK 不自动重复生成。
    with OpenAI(
        base_url=base_url,
        api_key=api_key,
        timeout=timeout_seconds,
        max_retries=0,
    ) as client:
        if input_images:
            with ExitStack() as stack:
                opened_images = [stack.enter_context(path.open("rb")) for path in input_images]
                request["image"] = opened_images if len(opened_images) > 1 else opened_images[0]
                result = client.images.edit(**request)
        else:
            result = client.images.generate(**request)

    return _encoded_images(getattr(result, "data", []))
