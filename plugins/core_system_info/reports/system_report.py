from __future__ import annotations

from plugins.core_system_info.reports.system_metrics import collect_system_report_metrics
from plugins.core_system_info.reports.system_report_output import (
    REPORT_HTML_PATH,
    REPORT_PNG_PATH,
    render_system_report_png,
    write_system_report_html,
)
from plugins.core_system_info.reports.system_report_style import load_system_report_style
from plugins.core_system_info.reports.system_report_template import render_system_report_html


def generate_report_html() -> None:
    metrics = collect_system_report_metrics()
    html_content = render_system_report_html(metrics, load_system_report_style())
    write_system_report_html(html_content, REPORT_HTML_PATH)
    print("报告已生成: report.html")


def get_png() -> str:
    generate_report_html()
    return str(render_system_report_png(html_path=REPORT_HTML_PATH, png_path=REPORT_PNG_PATH).resolve())


if __name__ == "__main__":
    generate_report_html()
    try:
        render_system_report_png(html_path=REPORT_HTML_PATH, png_path=REPORT_PNG_PATH)
    except ImportError:
        print("未找到 Selenium 截图模块，请手动截图 report.html")
