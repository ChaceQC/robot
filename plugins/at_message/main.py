from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.at_message.features import at_message


FEATURES = [
    at_message,
]


setup = setup_feature_modules(FEATURES)
