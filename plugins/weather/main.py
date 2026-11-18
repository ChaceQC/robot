from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.weather.features import weather


FEATURES = [
    weather,
]


setup = setup_feature_modules(FEATURES)
