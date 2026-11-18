from __future__ import annotations

from pathlib import Path

from robot_core.configuration.config.defaults import CONFIG_PATH
from robot_core.configuration.config.models import BotConfig, EmailConfig
from robot_core.configuration.config.snapshot import BotConfigSnapshotLoader
from robot_core.configuration.store import ConfigStore


class Config:
    """项目配置 Facade。"""

    CONFIG_PATH = CONFIG_PATH

    def __init__(self, store: ConfigStore | None = None) -> None:
        self.store = store or ConfigStore(self.CONFIG_PATH)
        self.snapshot_loader = BotConfigSnapshotLoader(self.store)
        self._settings = self.snapshot_loader.load()

    def reload(self) -> None:
        self.store.reload()
        self._settings = self.snapshot_loader.load()

    def set_config(
        self,
        host: str | None = None,
        ws_port: int | None = None,
        ws_token: str | None = None,
        http_port: int | None = None,
        http_token: str | None = None,
    ) -> None:
        self.store.set_many(
            "Bot",
            {
                "host": host,
                "ws_port": ws_port,
                "ws_token": ws_token,
                "http_port": http_port,
                "http_token": http_token,
            },
        )
        self.reload()

    def set_using_black(self, using_black: bool) -> None:
        self.store.set_permission_mode(using_black=using_black)
        self.reload()

    def set_using_white(self, using_white: bool) -> None:
        self.store.set_permission_mode(using_white=using_white)
        self.reload()

    @property
    def settings(self) -> BotConfig:
        return self._settings

    @property
    def http_url(self) -> str:
        return self._settings.http_url

    @property
    def http_headers(self) -> dict[str, str]:
        return self._settings.http_headers

    @property
    def ws_url(self) -> str:
        return self._settings.ws_url

    @property
    def self_id(self) -> str:
        return self._settings.self_id

    @property
    def owner_id(self) -> str:
        return self._settings.owner_id

    @property
    def using_black(self) -> bool:
        return self._settings.using_black

    @property
    def using_white(self) -> bool:
        return self._settings.using_white

    @property
    def per_min_max(self) -> int:
        return self._settings.per_min_max

    @property
    def database_path(self) -> Path:
        return self._settings.database_path

    @property
    def plugin_dir(self) -> Path:
        return self._settings.plugin_dir

    @property
    def auto_install_dependencies(self) -> bool:
        return self._settings.auto_install_dependencies

    @property
    def email(self) -> EmailConfig:
        return self._settings.email
