from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.github_opengraph.features import github_opengraph


FEATURES = [
    github_opengraph,
]


setup = setup_feature_modules(FEATURES)
