from __future__ import annotations

from pathlib import Path

from robot_core.configuration.config.defaults import (
    BOT_DEFAULTS,
    DEFAULT_DATABASE_PATH,
    DEFAULT_PLUGIN_DIR,
    EMAIL_DEFAULTS,
    LOGGING_DEFAULTS,
    OWNER_DEFAULTS,
    PERMISSION_DEFAULTS,
    PLUGIN_DEFAULTS,
)
from robot_core.configuration.config.models import BotConfig, EmailConfig
from robot_core.configuration.store import ConfigStore
from robot_core.foundation.paths import rel


class BotConfigSnapshotLoader:
    """从 ConfigStore 生成不可变 BotConfig 快照。"""

    def __init__(self, store: ConfigStore) -> None:
        self.store = store

    def load(self) -> BotConfig:
        db_path = Path(self.store.get("Storage", "database", fallback=str(DEFAULT_DATABASE_PATH)))
        plugin_dir = Path(self.store.get("Plugins", "directory", fallback=str(DEFAULT_PLUGIN_DIR)))
        email_sender = self.store.get("Email", "sender_email", fallback=EMAIL_DEFAULTS["sender_email"])
        email_to = self.store.get("Email", "to_email", fallback=email_sender or EMAIL_DEFAULTS["to_email"])
        return BotConfig(
            host=self.store.get("Bot", "host", fallback=BOT_DEFAULTS["host"]),
            ws_port=self.store.getint("Bot", "ws_port", BOT_DEFAULTS["ws_port"]),
            ws_token=self.store.get("Bot", "ws_token", fallback=BOT_DEFAULTS["ws_token"]),
            http_port=self.store.getint("Bot", "http_port", BOT_DEFAULTS["http_port"]),
            http_token=self.store.get("Bot", "http_token", fallback=BOT_DEFAULTS["http_token"]),
            self_id=str(self.store.get("Bot", "self_id", fallback=BOT_DEFAULTS["self_id"])),
            owner_id=str(self.store.get("Owner", "id", fallback=OWNER_DEFAULTS["id"])),
            using_black=self.store.getbool("Permission", "using_black", PERMISSION_DEFAULTS["using_black"]),
            using_white=self.store.getbool("Permission", "using_white", PERMISSION_DEFAULTS["using_white"]),
            per_min_max=self.store.getint("Permission", "per_min_max", PERMISSION_DEFAULTS["per_min_max"]),
            database_path=rel(db_path),
            plugin_dir=rel(plugin_dir),
            auto_install_dependencies=self.store.getbool(
                "Plugins",
                "auto_install_dependencies",
                PLUGIN_DEFAULTS["auto_install_dependencies"],
            ),
            log_level=self.store.get("Logging", "level", fallback=LOGGING_DEFAULTS["level"]).upper(),
            email=EmailConfig(
                enabled=self.store.getbool("Email", "enabled", EMAIL_DEFAULTS["enabled"]),
                smtp_server=self.store.get("Email", "smtp_server", fallback=EMAIL_DEFAULTS["smtp_server"]),
                smtp_port=self.store.getint("Email", "smtp_port", EMAIL_DEFAULTS["smtp_port"]),
                sender_email=email_sender,
                password=self.store.get("Email", "password", fallback=EMAIL_DEFAULTS["password"]),
                to_email=email_to,
                local_hostname=self.store.get("Email", "local_hostname", fallback=EMAIL_DEFAULTS["local_hostname"]),
                timeout_seconds=self.store.getint(
                    "Email",
                    "timeout_seconds",
                    EMAIL_DEFAULTS["timeout_seconds"],
                ),
            ),
        )
