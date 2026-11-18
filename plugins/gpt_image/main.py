from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.gpt_image.features import gpt_image


FEATURES = [gpt_image]


setup = setup_feature_modules(FEATURES)
