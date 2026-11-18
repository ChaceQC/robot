from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.fun.features import fun


FEATURES = [
    fun,
]


setup = setup_feature_modules(FEATURES)
