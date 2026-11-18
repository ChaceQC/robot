from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from robot_core.configuration.store.converters import ConfigValueConverters
from robot_core.configuration.store.environment import ConfigEnvironmentOverrides
from robot_core.configuration.store.file import ConfigParserFile


class ConfigStore:
    """config.ini 文件存取与环境变量覆盖服务。"""

    def __init__(self, path: str | Path, environ: Mapping[str, str] | None = None) -> None:
        self.file = ConfigParserFile(path)
        self.environment = ConfigEnvironmentOverrides(environ)
        self.converters = ConfigValueConverters()
        self.reload()

    @property
    def path(self) -> Path:
        return self.file.path

    @property
    def parser(self):
        return self.file.parser

    def reload(self) -> None:
        self.file.reload()

    def get(self, section: str, option: str, fallback: Any = None) -> str:
        override = self.environment.get(section, option)
        if override is not None:
            return override
        return self.parser.get(section, option, fallback=fallback)

    def getint(self, section: str, option: str, fallback: int) -> int:
        value = self.get(section, option, fallback=str(fallback))
        return self.converters.to_int(value, fallback)

    def getbool(self, section: str, option: str, fallback: bool) -> bool:
        value = self.get(section, option, fallback=str(fallback))
        return self.converters.to_bool(value, fallback)

    def set_many(self, section: str, values: Mapping[str, Any | None]) -> None:
        self._ensure_section(section)
        for key, value in values.items():
            if value is not None:
                self.parser.set(section, key, str(value))
        self.write()
        self.reload()

    def set_permission_mode(self, *, using_black: bool | None = None, using_white: bool | None = None) -> None:
        self._ensure_section("Permission")
        if using_black is not None:
            self.parser.set("Permission", "using_black", str(using_black))
            if using_black:
                self.parser.set("Permission", "using_white", "False")
        if using_white is not None:
            self.parser.set("Permission", "using_white", str(using_white))
            if using_white:
                self.parser.set("Permission", "using_black", "False")
        self.write()
        self.reload()

    def write(self) -> None:
        self.file.write()

    def _ensure_section(self, section: str) -> None:
        self.file.ensure_section(section)
