from __future__ import annotations

from typing import Any

from plugins.stats_system.reports.ranking_models import build_ranking_page_model
from plugins.stats_system.reports.ranking_sections import render_ranking_page
from plugins.stats_system.reports.ranking_style import load_ranking_style


def create_html_template(data: list[dict[str, Any]], total_messages: int, total_users: int, date_str: str) -> str:
    """创建发言排行 HTML。"""

    model = build_ranking_page_model(
        data,
        total_messages=total_messages,
        total_users=total_users,
        date_str=date_str,
    )
    return render_ranking_page(model, load_ranking_style())
