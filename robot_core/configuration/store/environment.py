from __future__ import annotations

import os
from collections.abc import Mapping


class ConfigEnvironmentOverrides:
    """ConfigStore 环境变量覆盖解析。"""

    def __init__(self, environ: Mapping[str, str] | None = None) -> None:
        self.environ = environ if environ is not None else os.environ

    def get(self, section: str, option: str) -> str | None:
        for key in self.keys(section, option):
            if key in self.environ:
                return self.environ[key]
        return None

    def keys(self, section: str, option: str) -> list[str]:
        return [
            f"ROBOT_{self._normalize(section)}_{self._normalize(option)}",
            f"ROBOT_{self._normalize(option)}",
        ]

    @staticmethod
    def _normalize(value: str) -> str:
        return value.upper().replace(" ", "_").replace("-", "_")
