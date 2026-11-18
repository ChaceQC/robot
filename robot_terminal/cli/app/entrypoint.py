from __future__ import annotations

import sys

from robot_terminal.cli.app.build_check import check_build
from robot_terminal.cli.app.shell import RobotShell


def main(argv: list[str] | None = None) -> None:
    args = sys.argv[1:] if argv is None else argv
    if args == ["--check-build"]:
        raise SystemExit(check_build())
    RobotShell().run(initial_commands=args)
