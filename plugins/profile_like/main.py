from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.profile_like.features import profile_like


FEATURES = [
    profile_like,
]


setup = setup_feature_modules(FEATURES)
