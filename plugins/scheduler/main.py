from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.scheduler.features import scheduler


FEATURES = [
    scheduler,
]


setup = setup_feature_modules(FEATURES)
