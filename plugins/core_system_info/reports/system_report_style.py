from __future__ import annotations

from pathlib import Path


def system_report_style_path() -> Path:
    return Path(__file__).parents[1] / "resources" / "system_report.css"


def load_system_report_style() -> str:
    return system_report_style_path().read_text(encoding="utf-8")
