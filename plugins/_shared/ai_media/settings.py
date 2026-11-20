from __future__ import annotations

from dataclasses import dataclass
from typing import Any


SETTINGS_NAMESPACE = "ai_talk_settings"
IMAGE_LIMITS = {
    "max_images": (1, 16),
    "max_image_bytes": (1024, 25 * 1024 * 1024),
    "max_image_pixels": (1, 64_000_000),
    "image_decode_seconds": (0.1, 30.0),
    "image_retention_days": (1, 365),
    "record_retention_days": (1, 365),
    "delivery_timeout_seconds": (1.0, 30.0),
    "max_active_image_generations": (1, 8),
    "image_generation_timeout_seconds": (1.0, 300.0),
}


@dataclass(frozen=True, slots=True)
class ImageSettings:
    max_images: int = 4
    max_image_bytes: int = 10 * 1024 * 1024
    max_image_pixels: int = 25_000_000
    image_decode_seconds: float = 5.0
    image_retention_days: int = 7
    record_retention_days: int = 30
    delivery_timeout_seconds: float = 10.0
    max_active_image_generations: int = 2
    image_generation_timeout_seconds: float = 300.0


def bounded_values(
    raw: dict[str, Any], limits: dict[str, tuple[int | float, int | float]],
) -> dict[str, int | float]:
    values: dict[str, int | float] = {}
    for name, (lower, upper) in limits.items():
        value = raw.get(name)
        if type(value) not in (int, float) or not lower <= value <= upper:
            continue
        # 小数边界用于秒数，也接收整数写法；张数等计数项只接受整数。
        if isinstance(lower, float):
            values[name] = float(value)
        elif isinstance(value, int):
            values[name] = value
    return values


def read_image_settings(storage: Any) -> ImageSettings:
    raw = storage.get_value(SETTINGS_NAMESPACE, "global", {})
    return ImageSettings(**bounded_values(raw, IMAGE_LIMITS)) if isinstance(raw, dict) else ImageSettings()
