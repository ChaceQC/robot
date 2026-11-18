from __future__ import annotations

from pathlib import Path


def ranking_style_path() -> Path:
    return Path(__file__).parents[1] / "resources" / "ranking_template.css"


def load_ranking_style() -> str:
    return ranking_style_path().read_text(encoding="utf-8")
