from __future__ import annotations

from robot_terminal.tui_core.logs.state import LogRenderState


class TableRenderCacheResetter:
    """业务表视图渲染前的日志渲染缓存重置器。"""

    def __init__(self, *, log_state: LogRenderState) -> None:
        self.log_state = log_state

    def reset(self) -> None:
        self.log_state.reset_render_cache()
