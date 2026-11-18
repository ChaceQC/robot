from __future__ import annotations

from robot_core.plugins.registration.features import setup_feature_modules
from plugins.media.bilibili import json_message as bilibili_json
from plugins.media.bilibili import search as bilibili_search
from plugins.media.bilibili import video as bilibili_video
from plugins.media.douyin import video as douyin_video
from plugins.media.forward import message as forward_msg


FEATURES = [
    bilibili_json,
    bilibili_video,
    douyin_video,
    bilibili_search,
    forward_msg,
]


setup = setup_feature_modules(FEATURES)
