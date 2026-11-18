from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.nowcoder.features import random_problem


FEATURES = [
    random_problem,
]


setup = setup_feature_modules(FEATURES)

