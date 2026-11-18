from __future__ import annotations

from robot_core.configuration.config.defaults import CONFIG_PATH
from robot_core.configuration.store.facade import ConfigStore


def get_vmy_api_token() -> str:
    return ConfigStore(CONFIG_PATH).get("Vmy", "api_token", fallback="")
