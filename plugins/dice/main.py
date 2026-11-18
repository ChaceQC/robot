from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.dice.features import dice


FEATURES = [
    dice,
]


setup = setup_feature_modules(FEATURES)
