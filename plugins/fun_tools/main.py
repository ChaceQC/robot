from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.fun_tools.image import avatar, beauty, random_anime_img, wallpaper
from plugins.fun_tools.randomizers import random_eat
from plugins.fun_tools.text import anime_quote, baike, funny_conversation, kfc, tongue_twister


FEATURES = [
    random_anime_img,
    baike,
    avatar,
    anime_quote,
    random_eat,
    kfc,
    tongue_twister,
    funny_conversation,
    wallpaper,
    beauty,
]


setup = setup_feature_modules(FEATURES)
