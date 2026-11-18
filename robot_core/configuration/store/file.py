from __future__ import annotations

import configparser
from pathlib import Path


class ConfigParserFile:
    """config.ini 文件 IO。"""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.parser = configparser.ConfigParser()

    def reload(self) -> None:
        self.parser = configparser.ConfigParser()
        self.parser.read(self.path, encoding="utf-8-sig")

    def write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            self.parser.write(f)

    def ensure_section(self, section: str) -> None:
        if not self.parser.has_section(section):
            self.parser.add_section(section)
