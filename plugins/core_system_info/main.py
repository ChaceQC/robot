from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.core_system_info.system import system_info


FEATURES = [
    system_info,
]


setup = setup_feature_modules(FEATURES)
