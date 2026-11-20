from __future__ import annotations

from robot_core.foundation.paths import BASE_DIR, DATA_DIR


CONFIG_PATH = BASE_DIR / "config.ini"
DEFAULT_DATABASE_PATH = DATA_DIR / "robot.sqlite3"
DEFAULT_PLUGIN_DIR = BASE_DIR / "plugins"

BOT_DEFAULTS = {
    "host": "127.0.0.1",
    "ws_port": 3001,
    "ws_token": "",
    "http_port": 3000,
    "http_token": "",
    "self_id": "",
}

OWNER_DEFAULTS = {
    "id": "",
}

PERMISSION_DEFAULTS = {
    "using_black": False,
    "using_white": False,
    "per_min_max": 10,
}

PLUGIN_DEFAULTS = {
    "auto_install_dependencies": False,
}

LOGGING_DEFAULTS = {
    "level": "INFO",
}

EMAIL_DEFAULTS = {
    "enabled": False,
    "smtp_server": "smtp.qq.com",
    "smtp_port": 465,
    "sender_email": "",
    "password": "",
    "to_email": "",
    "local_hostname": "robot.local",
    "timeout_seconds": 10,
}
