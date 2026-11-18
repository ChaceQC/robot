from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.stats_system.rankings import talk_rank_today, talk_rank_yesterday


FEATURES = [
    talk_rank_today,
    talk_rank_yesterday,
]


setup = setup_feature_modules(FEATURES)
