from __future__ import annotations

from typing import Any

from matplotlib.patches import FancyBboxPatch

from plugins.ai_tools.rendering.styles import get_font_properties


class InlineTextRenderer:
    """行内 Markdown 片段绘制器。"""

    def __init__(self, renderer: Any) -> None:
        self.renderer = renderer

    def render_line(self, segments: list[dict[str, Any]]) -> None:
        self.render_segments(segments, self.renderer.margin)

    def render_segments(self, segments: list[dict[str, Any]], x_pos: float) -> float:
        for segment in segments:
            if segment["type"] == "image":
                continue

            x_pos = self._render_segment(segment, x_pos)
            if segment != segments[-1] and segment["type"] != "inline_code":
                x_pos = self._render_space(x_pos)

        return x_pos

    def _font_properties(self, style_type: str) -> dict[str, Any]:
        return get_font_properties(
            style_type,
            text_color=self.renderer.text_color,
            code_text_color=self.renderer.code_text_color,
            monospace_font=self.renderer.monospace_font,
        )

    def _render_segment(self, segment: dict[str, Any], x_pos: float) -> float:
        font_properties = self._font_properties(segment["type"])
        if segment["type"] == "inline_code":
            return self._render_inline_code(segment, x_pos, font_properties)
        return self._render_plain_segment(segment, x_pos, font_properties)

    def _render_inline_code(
        self,
        segment: dict[str, Any],
        x_pos: float,
        font_properties: dict[str, Any],
    ) -> float:
        temp_text = self.renderer.ax.text(
            x_pos,
            self.renderer.current_y,
            segment["content"],
            fontsize=font_properties["size"],
            color=font_properties["color"],
            ha="left",
            va="baseline",
            fontfamily=font_properties["family"],
            fontweight=font_properties["weight"],
            style=font_properties["style"],
        )

        bbox = temp_text.get_window_extent(renderer=self.renderer.fig.canvas.get_renderer())
        bbox_inches = bbox.transformed(self.renderer.ax.transData.inverted())
        text_width = bbox_inches.width
        text_height = bbox_inches.height
        temp_text.remove()

        padding_h = 0.05
        padding_v = 0.02
        bg_y = self.renderer.current_y - text_height * 0.15

        code_bg = FancyBboxPatch(
            (x_pos - padding_h, bg_y - padding_v),
            text_width + 2 * padding_h,
            text_height + 2 * padding_v,
            boxstyle="round,pad=0.01",
            facecolor=self.renderer.code_bg_color,
            edgecolor=self.renderer.code_border_color,
            linewidth=0.5,
        )
        self.renderer.ax.add_patch(code_bg)

        self.renderer.ax.text(
            x_pos,
            self.renderer.current_y,
            segment["content"],
            fontsize=font_properties["size"],
            color=font_properties["color"],
            ha="left",
            va="baseline",
            fontfamily=font_properties["family"],
            fontweight=font_properties["weight"],
            style=font_properties["style"],
        )
        return x_pos + text_width + 2 * padding_h

    def _render_plain_segment(
        self,
        segment: dict[str, Any],
        x_pos: float,
        font_properties: dict[str, Any],
    ) -> float:
        if segment["type"] == "link":
            content = segment["text"]
            color = self.renderer.link_color
        else:
            content = segment["content"]
            color = font_properties["color"]

        text_obj = self.renderer.ax.text(
            x_pos,
            self.renderer.current_y,
            content,
            fontsize=font_properties["size"],
            color=color,
            ha="left",
            va="baseline",
            fontfamily=font_properties["family"],
            fontweight=font_properties["weight"],
            style=font_properties["style"],
        )
        bbox = text_obj.get_window_extent(renderer=self.renderer.fig.canvas.get_renderer())
        bbox_inches = bbox.transformed(self.renderer.ax.transData.inverted())
        return x_pos + bbox_inches.width

    def _render_space(self, x_pos: float) -> float:
        space_text = self.renderer.ax.text(
            x_pos,
            self.renderer.current_y,
            " ",
            fontsize=12,
            color=self.renderer.text_color,
            ha="left",
            va="baseline",
            fontfamily="sans-serif",
        )
        bbox = space_text.get_window_extent(renderer=self.renderer.fig.canvas.get_renderer())
        bbox_inches = bbox.transformed(self.renderer.ax.transData.inverted())
        return x_pos + bbox_inches.width
