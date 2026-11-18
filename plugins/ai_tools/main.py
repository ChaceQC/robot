from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.ai_tools.image import markdown_image, ty_image
from plugins.ai_tools.summary import ai_summary


FEATURES = [
    ai_summary,
    markdown_image,
    ty_image,
]


setup = setup_feature_modules(FEATURES)
