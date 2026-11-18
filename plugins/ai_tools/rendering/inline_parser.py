from __future__ import annotations

import re
from typing import Any


MarkdownSegment = dict[str, Any]
MarkdownLine = list[MarkdownSegment]

INLINE_PATTERNS: tuple[tuple[str, str], ...] = (
    (r"\*\*(.*?)\*\*", "bold"),
    (r"\*(.*?)\*", "italic"),
    (r"`(.*?)`", "inline_code"),
    (r"!\[([^\]]*)\]\(([^)]+)\)", "image"),
    (r"\[([^\]]+)\]\(([^)]+)\)", "link"),
    (r"\$(.*?)\$", "math"),
)


def split_text_with_styles(text: str) -> list[MarkdownSegment]:
    """将文本拆分为可渲染的行内样式片段。"""

    segments: list[MarkdownSegment] = []
    last_end = 0

    while last_end < len(text):
        earliest_match: tuple[re.Match[str], str] | None = None
        earliest_pos = len(text)

        for pattern, style_type in INLINE_PATTERNS:
            match = re.compile(pattern).search(text, last_end)
            if match and match.start() < earliest_pos:
                earliest_match = (match, style_type)
                earliest_pos = match.start()

        if earliest_match is None:
            if last_end < len(text):
                segments.append({"type": "text", "content": text[last_end:]})
            break

        match, style_type = earliest_match
        if match.start() > last_end:
            segments.append({"type": "text", "content": text[last_end:match.start()]})

        if style_type == "link":
            segments.append({"type": "link", "text": match.group(1), "url": match.group(2)})
        elif style_type == "image":
            segments.append({"type": "image", "alt": match.group(1), "url": match.group(2)})
        elif style_type in {"bold", "italic", "inline_code", "math"}:
            segments.append({"type": style_type, "content": match.group(1)})

        last_end = match.end()

    return segments


def wrap_text(segments: list[MarkdownSegment], max_chars: int = 80) -> list[MarkdownLine]:
    """将行内片段按近似字符宽度包装为多行。"""

    lines: list[MarkdownLine] = []
    current_line: MarkdownLine = []
    current_length = 0

    for segment in segments:
        if segment["type"] in {"text", "bold", "italic", "inline_code", "math"}:
            content = segment["content"]

            if segment["type"] == "text":
                words = content.split(" ")
                for word in words:
                    if not word:
                        continue
                    word_length = len(word)
                    if current_length + word_length > max_chars and current_line:
                        lines.append(current_line)
                        current_line = [{"type": segment["type"], "content": word}]
                        current_length = word_length
                    elif current_line and current_line[-1]["type"] == segment["type"]:
                        current_line[-1]["content"] += " " + word
                        current_length += word_length + 1
                    else:
                        current_line.append({"type": segment["type"], "content": word})
                        current_length += word_length + 1
            else:
                content_length = len(segment["content"])
                if current_length + content_length > max_chars and current_line:
                    lines.append(current_line)
                    current_line = [segment]
                    current_length = content_length
                else:
                    current_line.append(segment)
                    current_length += content_length
        elif segment["type"] == "link":
            link_length = len(segment["text"])
            if current_length + link_length > max_chars and current_line:
                lines.append(current_line)
                current_line = [segment]
                current_length = link_length
            else:
                current_line.append(segment)
                current_length += link_length
        elif segment["type"] == "image":
            if current_line:
                lines.append(current_line)
                current_line = []
            lines.append([segment])
            current_length = 0

    if current_line:
        lines.append(current_line)

    return lines
