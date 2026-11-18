from __future__ import annotations

import re
from typing import Any

from matplotlib.patches import FancyBboxPatch

from plugins.ai_tools.rendering.image_loader import load_image
from plugins.ai_tools.rendering.inline_parser import split_text_with_styles, wrap_text
from plugins.ai_tools.rendering.inline_text_renderer import InlineTextRenderer


class MarkdownBlockRenderer:
    """Markdown 块级元素绘制器。"""

    def __init__(self, renderer: Any) -> None:
        self.renderer = renderer
        self.inline = InlineTextRenderer(renderer)

    def render_header(self, text: str, level: int) -> None:
        fontsize = 24 - (level - 1) * 3
        color = self.renderer.header_colors[level - 1]

        self.renderer.ax.text(
            self.renderer.margin,
            self.renderer.current_y,
            text,
            fontsize=fontsize,
            fontweight="bold",
            color=color,
            ha="left",
            va="top",
            fontfamily="sans-serif",
        )

        self.renderer.current_y -= self.renderer.header_spacing
        self.renderer.update_min_y()

    def render_paragraph(self, text: str) -> None:
        img_pattern = re.compile(r"!\[([^\]]*)\]\(([^)]+)\)")
        img_matches = list(img_pattern.finditer(text))

        if not img_matches:
            self.render_text_segment(text)
            return

        last_end = 0
        for match in img_matches:
            before_text = text[last_end:match.start()].strip()
            if before_text:
                self.render_text_segment(before_text)
            self.render_image(match.group(1), match.group(2))
            last_end = match.end()

        after_text = text[last_end:].strip()
        if after_text:
            self.render_text_segment(after_text)

    def render_text_segment(self, text: str) -> None:
        segments = split_text_with_styles(text)
        lines = wrap_text(segments)

        for line_segments in lines:
            self.inline.render_line(line_segments)
            self.renderer.current_y -= self.renderer.line_height
            self.renderer.update_min_y()

        self.renderer.current_y -= self.renderer.paragraph_spacing
        self.renderer.update_min_y()

    def render_code_block(self, code: str) -> None:
        lines = code.split("\n")

        while lines and not lines[0].strip():
            lines.pop(0)
        while lines and not lines[-1].strip():
            lines.pop(-1)

        if not lines:
            return

        num_lines = len(lines)
        line_height = 0.2
        padding_top = 0.15
        padding_bottom = 0.15
        block_height = padding_top + num_lines * line_height + padding_bottom
        start_y = self.renderer.current_y
        background_y = self.renderer.current_y - block_height

        code_rect = FancyBboxPatch(
            (self.renderer.margin, background_y),
            self.renderer.figsize[0] - 2 * self.renderer.margin,
            block_height,
            boxstyle="round,pad=0.05",
            facecolor=self.renderer.code_bg_color,
            edgecolor=self.renderer.code_border_color,
            linewidth=1,
        )
        self.renderer.ax.add_patch(code_rect)

        for index, line in enumerate(lines):
            y_pos = start_y - padding_top - index * line_height
            self.renderer.ax.text(
                self.renderer.margin + 0.1,
                y_pos,
                line,
                fontsize=10,
                fontfamily=self.renderer.monospace_font,
                color=self.renderer.code_text_color,
                ha="left",
                va="top",
            )
            self.renderer.update_min_y(y_pos)

        self.renderer.current_y = background_y - self.renderer.code_block_spacing
        self.renderer.update_min_y()

    def render_list(self, items: list[str]) -> None:
        for item in items:
            if not item.strip():
                self.renderer.current_y -= self.renderer.line_height
                self.renderer.update_min_y()
                continue

            stripped_item = item.lstrip()
            indent_spaces = len(item) - len(stripped_item)
            indent_level = indent_spaces // 2
            content = re.sub(r"^[\-\*\+]\s*", "", stripped_item)

            x_pos = self.renderer.margin + indent_level * 0.2
            self.renderer.ax.plot(
                x_pos,
                self.renderer.current_y + 0.075,
                "o",
                markersize=4,
                color=self.renderer.text_color,
            )

            segments = split_text_with_styles(content)
            self.inline.render_segments(segments, x_pos + 0.15)

            self.renderer.current_y -= self.renderer.line_height
            self.renderer.update_min_y()

        self.renderer.current_y -= self.renderer.paragraph_spacing
        self.renderer.update_min_y()

    def render_horizontal_line(self) -> None:
        line_y = self.renderer.current_y - self.renderer.line_height / 2
        self.renderer.ax.axhline(
            y=line_y,
            xmin=self.renderer.margin / self.renderer.figsize[0],
            xmax=1 - self.renderer.margin / self.renderer.figsize[0],
            color=self.renderer.text_color,
            linewidth=1,
        )
        self.renderer.current_y -= self.renderer.line_height
        self.renderer.update_min_y()

    def render_image(self, alt_text: str, img_path: str) -> None:
        try:
            img = load_image(img_path)

            max_width = self.renderer.figsize[0] - 2 * self.renderer.margin
            width_ratio = max_width / img.width
            new_width = max_width
            new_height = img.height * width_ratio

            img_x = self.renderer.margin
            img_y = self.renderer.current_y - new_height

            if img_y < 0.5:
                needed_height = self.renderer.figsize[1] - img_y + 0.5
                self.renderer.fig.set_size_inches(self.renderer.figsize[0], needed_height)
                self.renderer.ax.set_ylim(img_y - 0.5, self.renderer.figsize[1])

            self.renderer.ax.imshow(
                img,
                extent=[img_x, img_x + new_width, img_y, img_y + new_height],
                aspect="auto",
                zorder=1,
            )

            self.renderer.current_y = img_y - 0.3
            self.renderer.update_min_y()
        except Exception:
            self.renderer.ax.text(
                self.renderer.margin,
                self.renderer.current_y,
                f"图片: {alt_text} ({img_path})",
                fontsize=12,
                color=self.renderer.link_color,
                ha="left",
                va="top",
                fontfamily="sans-serif",
            )
            self.renderer.current_y -= self.renderer.line_height
            self.renderer.update_min_y()
