from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.core_basic.features import test, user_menu


FEATURES = [
    test,
    user_menu,
]


setup = setup_feature_modules(FEATURES)
