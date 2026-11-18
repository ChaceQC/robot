from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.group_notice.features import group_blacklist, group_decrease, group_increase


FEATURES = [
    group_blacklist,
    group_decrease,
    group_increase,
]


setup = setup_feature_modules(FEATURES)
