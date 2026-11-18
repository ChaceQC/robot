from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class MarkdownTheme:
    bg_color: str
    text_color: str
    header_colors: list[str]
    code_bg_color: str
    code_text_color: str
    code_border_color: str
    link_color: str


THEMES: dict[str, MarkdownTheme] = {
    "dark": MarkdownTheme(
        bg_color="#2d2d2d",
        text_color="#ffffff",
        header_colors=["#ff6b6b", "#ffa36b", "#ffd56b", "#6bff6b", "#6bd4ff", "#a36bff"],
        code_bg_color="#3d3d3d",
        code_text_color="#e6e6e6",
        code_border_color="#555",
        link_color="#6bd4ff",
    ),
    "github": MarkdownTheme(
        bg_color="#ffffff",
        text_color="#24292e",
        header_colors=["#24292e", "#24292e", "#24292e", "#24292e", "#24292e", "#24292e"],
        code_bg_color="#f6f8fa",
        code_text_color="#24292e",
        code_border_color="#e1e4e8",
        link_color="#0366d6",
    ),
    "default": MarkdownTheme(
        bg_color="#ffffff",
        text_color="#333333",
        header_colors=["#2c3e50", "#34495e", "#7f8c8d", "#95a5a6", "#bdc3c7", "#ecf0f1"],
        code_bg_color="#f8f9fa",
        code_text_color="#333333",
        code_border_color="#dee2e6",
        link_color="#007bff",
    ),
}


def resolve_theme(style: str) -> MarkdownTheme:
    return THEMES.get(style, THEMES["default"])


def apply_render_style(renderer: Any, style: str) -> None:
    theme = resolve_theme(style)
    renderer.bg_color = theme.bg_color
    renderer.text_color = theme.text_color
    renderer.header_colors = theme.header_colors
    renderer.code_bg_color = theme.code_bg_color
    renderer.code_text_color = theme.code_text_color
    renderer.code_border_color = theme.code_border_color
    renderer.link_color = theme.link_color

    renderer.fig.patch.set_facecolor(theme.bg_color)
    renderer.ax.set_facecolor(theme.bg_color)


def get_font_properties(
    style_type: str,
    *,
    text_color: str,
    code_text_color: str,
    monospace_font: str,
) -> dict[str, Any]:
    base_props: dict[str, Any] = {
        "size": 12,
        "color": text_color,
        "family": "sans-serif",
        "weight": "normal",
        "style": "normal",
    }

    if style_type == "bold":
        return {**base_props, "weight": "bold"}
    if style_type == "italic":
        return {**base_props, "style": "italic"}
    if style_type == "inline_code":
        return {
            "size": 11,
            "color": code_text_color,
            "family": monospace_font,
            "weight": "normal",
            "style": "normal",
        }
    return base_props
