from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.music.features import music_choice, music_search


FEATURES = [
    music_search,
    music_choice,
]


setup = setup_feature_modules(FEATURES)
