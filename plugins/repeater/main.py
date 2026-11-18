from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.repeater.features import repeater


FEATURES = [
    repeater,
]


setup = setup_feature_modules(FEATURES)
