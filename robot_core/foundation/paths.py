from __future__ import annotations

from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "data"
LOG_DIR = BASE_DIR / "logs"
FILES_DIR = BASE_DIR / "files"
PLUGIN_DIR = BASE_DIR / "plugins"


def ensure_runtime_dirs() -> None:
    for path in (DATA_DIR, LOG_DIR, FILES_DIR):
        path.mkdir(parents=True, exist_ok=True)


def rel(path: str | Path) -> Path:
    p = Path(path)
    return p if p.is_absolute() else BASE_DIR / p
