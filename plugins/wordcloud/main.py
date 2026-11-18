from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.wordcloud.features import group_word_cloud, my_word_cloud


FEATURES = [
    group_word_cloud,
    my_word_cloud,
]


setup = setup_feature_modules(FEATURES)
