from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.auto_apply.features import auto_apply


FEATURES = [
    auto_apply,
]


setup = setup_feature_modules(FEATURES)
