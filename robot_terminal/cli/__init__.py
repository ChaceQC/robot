from __future__ import annotations

from typing import TYPE_CHECKING

from robot_terminal.cli.app import __getattr__, check_build, main

if TYPE_CHECKING:
    from robot_terminal.cli.app import RobotShell

__all__ = ["RobotShell", "check_build", "main"]
