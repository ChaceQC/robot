from __future__ import annotations

from typing import TYPE_CHECKING

from robot_terminal.cli.app.build_check import check_build
from robot_terminal.cli.app.entrypoint import main

if TYPE_CHECKING:
    from robot_terminal.cli.app.shell import RobotShell

__all__ = ["RobotShell", "check_build", "main"]


def __getattr__(name: str) -> type[RobotShell]:
    if name == "RobotShell":
        from robot_terminal.cli.app.shell import RobotShell

        return RobotShell
    raise AttributeError(name)
