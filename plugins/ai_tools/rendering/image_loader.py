from __future__ import annotations

import requests
from PIL import Image


def load_image(img_path: str) -> Image.Image:
    """加载网络或本地图片。"""

    if img_path.startswith(("http://", "https://")):
        response = requests.get(img_path, stream=True)
        response.raise_for_status()
        return Image.open(response.raw)
    return Image.open(img_path)
