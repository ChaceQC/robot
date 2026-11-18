from __future__ import annotations

from robot_terminal.tui_core.detail.view.controller import TuiDetailViewController
from robot_terminal.tui_core.detail.view.factory import create_default_detail_view_controller
from robot_terminal.tui_core.detail.view.protocols import DetailWidget

__all__ = ["DetailWidget", "TuiDetailViewController", "create_default_detail_view_controller"]
