from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.fortune.features import fortune


FEATURES = [
    fortune,
]


setup = setup_feature_modules(FEATURES)
