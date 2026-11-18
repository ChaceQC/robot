from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.ai_talk.features import ai_talk


FEATURES = [
    ai_talk,
]


setup = setup_feature_modules(FEATURES)
