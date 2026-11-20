from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class LoadedPlugin:
    name: str
    path: Path
    commands: int
    load_time: float
    cleanup: Callable[[], None] | None = None
    startup_callbacks: tuple[Callable[[], None], ...] = ()


@dataclass(slots=True)
class FailedPlugin:
    name: str
    path: Path
    error: str
    missing_dependency: str | None = None


@dataclass(slots=True)
class PluginDependency:
    module: str
    package: str


@dataclass(slots=True)
class PluginSpec:
    name: str
    root: Path
    entry: Path
    manifest: dict[str, Any]
    dependencies: list[PluginDependency]
