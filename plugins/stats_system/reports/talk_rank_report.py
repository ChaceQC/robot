from __future__ import annotations

import os
from datetime import datetime

from plugins.stats_system.reports.ranking_data import build_rank_data
from plugins.stats_system.reports.ranking_template import create_html_template
from plugins.core_system_info.reports.selenium_renderer import generate_image_with_selenium


def talk_rank(group_id: str, date: str | None = None) -> str:
    try:
        if date is None:
            date = datetime.now().strftime("%Y-%m-%d")

        top_users, total_messages, total_users = build_rank_data(group_id, date)
        html_content = create_html_template(top_users, total_messages, total_users, date)

        output_dir = "output"
        os.makedirs(output_dir, exist_ok=True)

        html_file = os.path.join(output_dir, f"{group_id}_{date}_rank.html")
        with open(html_file, "w", encoding="utf-8") as file:
            file.write(html_content)

        output_file = os.path.abspath(os.path.join(output_dir, f"{group_id}_{date}_rank.png"))
        success = generate_image_with_selenium(html_file, output_file, height=1850, width=700)
        if success:
            return output_file
        raise RuntimeError("生成图片失败")

    except Exception as e:
        print(f"生成排行图片时出错: {e}")
        return ""


if __name__ == "__main__":
    group_id = "661977139"
    test_date = "2025-12-13"
    print(f"Generating rank for group {group_id} on {test_date}...")
    img_path = talk_rank(group_id, test_date)
    if img_path:
        print(f"Success! Image generated at: {img_path}")
        os.startfile(img_path)
    else:
        print("Failed to generate image.")
