from __future__ import annotations

from pathlib import Path

from robot_core.foundation.paths import FILES_DIR


REPORT_HTML_PATH = FILES_DIR / "report.html"
REPORT_PNG_PATH = FILES_DIR / "report.png"


def write_system_report_html(html_content: str, output_path: Path = REPORT_HTML_PATH) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(html_content, encoding="utf-8")
    return output_path


def render_system_report_png(
    *,
    html_path: Path = REPORT_HTML_PATH,
    png_path: Path = REPORT_PNG_PATH,
    width: int = 700,
    height: int = 800,
) -> Path:
    from plugins.core_system_info.reports.selenium_renderer import generate_image_with_selenium

    generate_image_with_selenium(str(html_path), str(png_path), width=width, height=height)
    return png_path
