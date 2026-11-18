from __future__ import annotations

import matplotlib.font_manager as fm
import matplotlib.pyplot as plt


DEFAULT_SANS_SERIF_FONTS = ["Microsoft YaHei", "DejaVu Sans"]
DEFAULT_MONOSPACE_FONTS = ["SimHei", "Microsoft YaHei", "DejaVu Sans Mono"]
CHINESE_MONOSPACE_CANDIDATES = ["SimHei", "Microsoft YaHei", "DejaVu Sans"]


def configure_matplotlib_fonts() -> None:
    """配置 matplotlib 中文和等宽字体。"""

    plt.rcParams["font.sans-serif"] = DEFAULT_SANS_SERIF_FONTS
    plt.rcParams["axes.unicode_minus"] = False
    plt.rcParams["font.family"] = "sans-serif"
    plt.rcParams["font.monospace"] = DEFAULT_MONOSPACE_FONTS


def get_chinese_monospace_font() -> str:
    """获取当前环境可用的中文等宽候选字体。"""

    available_fonts = {font.name for font in fm.fontManager.ttflist}
    for font in CHINESE_MONOSPACE_CANDIDATES:
        if font in available_fonts:
            return font
    return "DejaVu Sans Mono"
